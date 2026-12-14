#!/usr/bin/env python3
"""Reconstruct native Qwen4 target and draft row bounds before making any GPU calls."""
from pathlib import Path
from hashlib import sha256
from subprocess import check_output
p=Path("crates/cuda/src/qwen4_runner.rs")
old=check_output(["git","show",f"8d3b984:{p}"]).decode()
assert "let max_m = eff_chunk.max(MAX_BATCH_SLOTS);" in old
assert "(n_slots.min(64) * 16).max(1024)" in old and "const MAX_BATCH_SLOTS: usize = 64;" in old
print("runner",sha256(old.encode()).hexdigest())
# The dimensions below were transcribed from the measured native config.
n,nv,kd,vd=30,32,16*128,32*128
vocab=248320
cd=2*kd+vd
tiles=(vocab+15)//16
def aligned(n):return (n+255)//256*256
def dependent_bytes(rows,logits):
    taps=n*rows*(4*(kd+vd+2*nv)+2*(cd+vd+2*nv))
    argmax=2*aligned(rows*tiles*4)
    # out_toks, verify_toks_host, b_slot_pos and ten five-pointer QSA tables
    aux=rows*(3*4+10*5*8)
    return taps+argmax+aux+logits*vocab*4
print("slots chunk width total_rows old_forward old_commit old_taps new_forward new_taps logit_rows saved_verify_bytes")
for b in (1,2,4,5,8,9,16,32,64):
    for chunk in (64,2048):
        old_rows=1024 if b>1 else 64
        new_rows=max(b*16,64)
        saved=dependent_bytes(old_rows,256 if b>1 else 64)-dependent_bytes(new_rows,min(new_rows,256))
        for w in (8,16):
            print(b,chunk,w,b*w,max(chunk,64),max(chunk,b*8),old_rows,max(chunk,new_rows),new_rows,min(new_rows,256),saved)
unsafe=[]
for slots in range(2,65):
    for b in range(2,slots+1):
        for width in (8,16):
            m=b*width
            if m>64:unsafe.append((slots,b,width))
            assert max(64,slots*16)>=m
print("at_min_chunk",len(unsafe),"oversized plans of",2*sum(range(1,64)),"first",unsafe[0])
print("two_slot_bytes_saved",dependent_bytes(1024,256)-dependent_bytes(64,64))
