#!/usr/bin/env python3
"""Keep separate references for each input and sampling regime, and check serial and batched IDs."""
from collections import Counter
from pathlib import Path
import hashlib,json,sys

def common(x,y):
    return next((i for i,(a,b) in enumerate(zip(x,y)) if a!=b),min(len(x),len(y)))
ref={}
for filename in sys.argv[1:]:
    p=Path(filename)
    print("FILE",p.name,hashlib.sha256(p.read_bytes()).hexdigest())
    inputs={}
    ctrl={}
    seen=set()
    counts=Counter()
    for s in p.read_text().splitlines():
        if s.startswith("MODE "):
            mode=s.split()[1]
            inputs={}
            ctrl={}
            sampled=mode.startswith("sample")
        if s.startswith("INPUT "):
            _,key,ids=s.split(" ",2)
            inputs[key]=tuple(json.loads(ids))
        if s.startswith("RESULT "):
            _,case,name,slot,rounds,pf,sec,ids=s.split(" ",7)
            ids=json.loads(ids)
            assert ids and len(inputs)==3
            idx=(sampled,inputs[name])
            if case=="native":
                if mode in ("ordinary","greedy","sample1") or idx not in ref:
                    ref[idx]=ids
                ctrl[name]=ids
            if case=="pair":ctrl.setdefault(name,ids)
            a,b=ref[idx],ctrl.get(name,ref[idx])
            assert len(a)>=len(ids) and len(b)>=len(ids)
            n,m=common(ids,a),common(ids,b)
            counts["rows"]+=1
            counts["ordinary_equal"]+=n==len(ids)
            counts["local_equal"]+=m==len(ids)
            print("CASE",mode,case,name,"slot",slot,"ordinary_prefix",n,"local_prefix",m,"size",len(ids),
                  "mismatch",a[n:n+1] if n<len(ids) else [],ids[n:n+1],"spec_rounds",rounds,
                  "step_s",sec,"prefill_s",pf)
            seen.add((mode,case))
    assert seen
    print("SCORE",dict(counts))
