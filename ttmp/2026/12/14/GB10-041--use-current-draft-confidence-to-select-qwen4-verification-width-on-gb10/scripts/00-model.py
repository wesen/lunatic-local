#!/usr/bin/env python3
"""Choose a single monotone decision boundary on one seed. Keep later seeds untouched."""
from collections import defaultdict
from pathlib import Path
import gzip
import json
import runpy
import sys
from statistics import median
import numpy as np

trace=Path("ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts/ring.json.gz")
source=Path("ttmp/2026/12/14/GB10-034--couple-qwen4-draft-proposals-to-the-target-sampler-on-gb10/scripts/01-choices.py")
api=runpy.run_path(str(source))

def costs():
    # Match prompt-level short observations at both widths. Keep the same prompt mix.
    data=defaultdict(list)
    for g in json.load(gzip.open(trace)):
        if g["dense"] and g["width"] in (4,8):
            data[g["prompt"],g["width"]].append(g["span_ns"]/1e6)
    pairs=sorted(k for k,w in data if w==4 and (k,8) in data)
    for k in pairs:
        print("PAIR",k,*(round(median(data[k,w]),6) for w in (4,8)))
    return tuple(median(median(data[k,w]) for k in pairs) for w in (4,8))

def read(cases):
    results=[]
    excluded=0
    for case in cases:
        for _ in api["check"](case):pass
        if case["kind"]=="warmup":continue
        ema=3.5
        # The last block can be truncated or contain a stop. Omit it from this screen.
        for row in case["records"][:-1]:
            w,n=int(row[1]),int(row[2])
            if w==8:
                score=row[32:].view("<f4").reshape(7,32)[:,:16]
                best=score.max(axis=1)
                p=1./np.exp(score-best[:,None]).sum(axis=1)
                # Position four is the first additional useful output of the wider graph.
                survival=np.cumprod(p)
                results.append((case["kind"],int(row[5]),n,ema,survival[3],survival[3:].sum()))
            else:
                excluded+=1
            ema=.7*ema+.3*(n-1)
    print("EXCLUDED transition rows",excluded,"and final round per request")
    names=("kind","dense","n","ema","reach4","extra")
    return dict(zip(names,[np.asarray(x) for x in zip(*results,strict=True)],strict=True))

def fit(score,n,t4,t8):
    # Sweep distinct scores in descending order. Evaluate a width-eight prefix of that order.
    order=np.argsort(-score,kind="stable")
    ranked=score[order]
    ends=np.r_[np.flatnonzero(np.diff(ranked)),len(n)-1]
    base=np.minimum(4,n).sum()
    extra=np.cumsum(np.maximum(n[order]-4,0))[ends]
    rates=(base+extra)/(len(n)*t4+(1+ends)*(t8-t4))
    i=rates.argmax()
    if rates[i]<=base/(len(n)*t4):
        return float("inf")
    return float(ranked[ends[i]])

def report(data,t4,t8,thresholds):
    n=data["n"]
    scores=dict(always4=n<0,always8=n>0,recent=data["ema"]>=2.15,
                best_single_round=n>4)
    for k,limit in thresholds.items():
        scores[k]=data[k]>=limit
    for kind in ["all", *sorted(set(data["kind"]))]:
        valid=data["kind"]==kind if kind!="all" else n>0
        for key,w8 in scores.items():
            progress=np.where(w8[valid],n[valid],np.minimum(n[valid],4))
            time=np.where(w8[valid],t8,t4)
            print("SCREEN",kind,key,len(progress),int(w8[valid].sum()),int(progress.sum()),
                  round(time.sum(),5),round(1000*progress.sum()/time.sum(),5))

if __name__=="__main__":
    t4,t8=costs()
    print("COST_4_8",t4,t8,"ratio",t8/t4)
    # Equal scores stay together. Two equally expensive widths always choose the longer one when useful.
    test=np.array([2.,1.,1.,0.])
    assert fit(test,np.array([8,8,8,1]),1.,1.5)==1.
    assert fit(test,np.array([1,1,1,1]),1.,1.5)==float("inf")
    print("PASS equal-score groups and no extra progress")
    if len(sys.argv)>1:
        groups=api["read"](Path(sys.argv[1]))
        for name in ("fit","test","beyond"):
            print("GROUP",name)
            d=read(groups[name])
            if name=="fit":
                thresholds={k:fit(d[k],d["n"],t4,t8) for k in ("reach4","extra","ema")}
                print("THRESHOLDS",thresholds)
            report(d,t4,t8,thresholds)
