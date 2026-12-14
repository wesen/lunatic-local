#!/usr/bin/env python3
"""Count collisions in the simultaneous set of old partial keys plus new writes."""
from pathlib import Path
import subprocess
base="d57cf0b"
def read(name):return subprocess.check_output(["git","show",base+":"+name],text=True,cwd=Path(__file__).resolve().parent)
rust=read("crates/cuda/src/qwen4_runner.rs")
cu=read("crates/cuda/cu/qwen4_qsa.cu")
assert 'let tail_cap = if n_slots > 1 {\n            cfg.indexer_compress_ratio' in rust
assert 'a.batched ? (pos % a.kpool) : (pos % a.tail_cap)' in cu
assert 'int tcap = a.batched ? kp : a.tail_cap;' in cu
assert rust.index('launch("q4_qsa_prep_append"')<rust.index('launch("q4_qsa_pool_update"')
k=4
print("frozen",base,"pool",k)
for chunk in (64,2048,4096):
    cap=chunk+k-1
    trials=0
    for p in [0,cap-k,cap,2*cap]:
        for extra in range(k):
            pos=p+extra
            first=pos-pos%k
            for width in (1,4,8,12,16,chunk):
                live=range(first,pos+width)
                for old in (k,cap):
                    clashes=len(live)-len({x%old for x in live})
                    assert clashes==max(len(live)-old,0)
                    if old==cap:assert clashes==0
                trials+=1
    print("working_capacity",cap,"cases",trials,"byte_per_slot_10_layers_128_float",cap*128*4*10)
for pos,width in [(0,1),(0,4),(3,4),(0,8),(3,16),(0,46),(0,2048),(0,4096),(4095,4096)]:
    old=list(range(pos-pos%k,pos))
    new=list(range(pos,pos+width))
    print("position",pos,"width",width,"old_live",len(old),"writes_reused",len(new)-len(set(i%k for i in new)),
        "overwritten_prior",len({i%k for i in old}&{i%k for i in new}),"needed",len(old+new))
live=range(4095-4095%4,4095+4096)
assert len(set(i%4098 for i in live))==len(live)-1
print("one_less_capacity_4098 aliases",live[0],live[-1])
for slots in [1,2,16,17,64]:
    chunk=2048 if slots>16 else 4096
    old=(chunk+k-1).bit_length()
    original=(2**old if slots==1 else k)*10*128*4*slots
    fixed=(chunk+k-1)*10*128*4*slots
    print("slots",slots,"chunk",chunk,"old_MiB",original/2**20,"proposed_MiB",fixed/2**20,"delta_MiB",(fixed-original)/2**20)
