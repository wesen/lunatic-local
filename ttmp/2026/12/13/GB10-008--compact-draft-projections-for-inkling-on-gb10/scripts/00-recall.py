#!/usr/bin/env python3
"""Compare training-free rankings on token traces. No served prompt determines static membership."""
from pathlib import Path
import hashlib, json, re, sys
import numpy as np

root=Path("/home/manuel/data/inkling/models/Inkling-2-Mini")
draft=Path("df2/model.safetensors")
V=200058
toks=json.loads((root/"tokenizer.json").read_text())
ids=np.arange(V)
ascii_ok=np.zeros(V,dtype=bool)
pinned=np.zeros(V,dtype=bool)
for tok,i in toks["model"]["vocab"].items():
    if i>=V:
        continue
    ascii_ok[i]=bool(tok) and all(33<=ord(c)<=126 or ord(c) in (0x120,0x10a,0x109,0x10d) for c in tok)
    pinned[i]=len(tok)<=1
for item in toks["added_tokens"]:
    if item["id"]<V:
        pinned[item["id"]]=True
print("numpy",np.__version__,"vocab",V,"ascii",int(ascii_ok.sum()),"single_or_added",int(pinned.sum()))


def norm(path,key):
    with path.open("rb") as f:
        ln=int.from_bytes(f.read(8),"little")
        w=json.loads(f.read(ln))[key]
        assert w["dtype"]=="BF16"
        table=np.memmap(path,dtype="<u2",mode="r",offset=ln+8+w["data_offsets"][0],shape=tuple(w["shape"]))
        u=(table[:V].astype("<u4")<<16).view("<f4")
        return (u*u).sum(axis=1)**.5,(u[:,::4]*u[:,::4]).sum(axis=1)


pred,p4=norm(draft,"candidate_selector.predecessor_codebook")
succ,s4=norm(draft,"candidate_selector.successor_codebook")
markov,_=norm(root/"mtp.safetensors","markov_head.markov_w1.weight")
prior=(p4+s4)**.5*np.where(ids<40000,1.35,np.where(ids<100000,1.15,1.0))*np.where(ascii_ok,2.5,1.)
prior[:1024]=np.inf
# The Qwen special-token interval is entirely above V. Use valid IDs only.
dspark=markov+1.1*ascii_ok
dspark[pinned | (ids<512) | (ids>=V-256)]=np.inf
scores={"Qwen":prior,"joint":np.hypot(pred,succ),"pred":pred,"succ":succ,
        "Markov":markov,"DSpark":dspark,"rank":-ids.astype(float),
        "small_joint":-np.hypot(pred,succ),"small_pred":-pred,"small_succ":-succ,
        "small_pred_sampled":-p4,"small_joint_sampled":-(p4+s4),
        "normratio":succ/np.maximum(pred,np.finfo("float32").tiny)}
traces={}
for line in Path(sys.argv[1]).read_text().splitlines():
    if line.startswith("CASE "):
        _,key,n,raw=line.split(" ",3)
        traces[key]=dict(prompt=json.loads(raw), rows=[])
    if line.startswith("TRACE "):
        key=line.split()[1]
        guesses,confs,top=map(json.loads,re.findall(r"\[.*?\]",line))
        traces[key]["rows"].append((guesses,top))
    if line.startswith("TRUTH "):
        _,key,raw=line.split(" ",2)
        traces[key]["truth"]=json.loads(raw)
print("trace",hashlib.sha256(Path(sys.argv[1]).read_bytes()).hexdigest(),list(traces))
# An empty dynamic ring and the ring after inserting prior tokens bound context coverage.
# All fixtures fit in the existing 4096-slot ring. No eviction is required.
observed=[]
for key,d in traces.items():
    seen=set(d["prompt"])
    for i,(g,top) in enumerate(d["rows"]):
        truth=d["truth"]
        assert truth[i]==g[0]
        seen.add(g[0])
        assert len(seen)<4096
        for j,x in enumerate(g[1:]):
            correct=i+j+1<len(truth) and g[1:2+j]==truth[i+1:i+2+j]
            observed.append((x,x in seen,correct,top[16*j],top[16*j] in seen,top[16*j:16*j+16]))
observed_ids=np.array([r[0] for r in observed])
history=np.array([r[1] for r in observed])
correct=np.array([r[2] for r in observed])
top1=np.array([r[3] for r in observed])
seen_top1=np.array([r[4] for r in observed])
all16=np.array([r[5] for r in observed])
print("guesses",len(observed),"correct prefixes",int(correct.sum()),"top16",all16.size)
print("prior,static_capacity,missing_guesses,missing_after_context,missing_correct_after_context,missing_top1_after_context,missing_any_top16_static,prior_cutoff")
for key,sc in scores.items():
    order=np.lexsort((ids,-sc))
    # Existing Qwen static tier and the power-of-two alternatives bracketing DSpark's total.
    for n in (8192,16384,28672,36864,61440):
        include=np.zeros(V,dtype=bool)
        include[order[:n]]=True
        miss=~include[observed_ids]
        print(key,n,int(miss.sum()),int((miss&~history).sum()),int((miss&~history&correct).sum()),
              int((~include[top1]&~seen_top1).sum()),int((~include[all16]).sum()),float(sc[order[n-1]]),sep=",")
