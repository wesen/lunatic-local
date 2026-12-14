#!/usr/bin/env python3
"""Causal, fixed-anchor screen. Proposers receive only committed IDs ending at the anchor."""
import collections as c
import json,runpy
from pathlib import Path
here=Path(__file__).resolve().parent
read=runpy.run_path(str(here/"01-reduce.py"))["read"]
log=here.parents[1]/"GB10-028--reduce-qwen4-verification-time-on-dgx-spark"/"scripts/04-routes.txt"

def rounds():
    rows=[]
    for line in log.read_text().splitlines():
        if line.startswith("TRACE "):
            _,index,w,n,pos,dense,ext,tail=line.split(" ",7)
            block,p=json.JSONDecoder().raw_decode(tail)
            accepted=json.loads(tail[p:])
            assert len(accepted)==int(n) and len(block)==int(w)
            rows.append((int(index),block,accepted))
        elif line.startswith("METRIC draft "):
            name=line.split()[2]
            if name=="structured":
                inp,gold,*_=read(here/"00-plain.txt")["base"]["plain"][name]
                for index,block,accepted in rows:
                    i=index-1
                    if i+16>=len(gold):continue
                    assert gold[i]==block[0] and gold[index:index+len(accepted)]==accepted
                    assert score(block,gold[i:i+16])==len(accepted)
                    yield inp+gold[:index],block,gold[i:i+16]
            rows=[]

def score(x,y):
    return next((i for i,(a,b) in enumerate(zip(x,y)) if a!=b),len(x))

def periods(h,span):
    # Compare only data known at the start of this round.
    for p in range(16,min(2048,len(h)//3,len(h)-span)+1):
        n=len(h)-p
        yield sum(a==b for a,b in zip(h[-span:],h[n-span:n])),p

def predict(h,p,method):
    seq=[h[-1]]
    for j in range(1,16):
        a,b,c=h[j-1-p],h[j-1-2*p],h[j-1-3*p]
        if "cycle" in method and a==c:
            x=b
        elif "delta" in method and a-b==b-c and 0<=a+(a-b)<248320:
            x=a+(a-b)
        else:
            x=a
        seq.append(x)
    return seq

if __name__=="__main__":
    samples=list(rounds())
    ref=sum(score(x,y) for h,x,y in samples)
    print("samples",len(samples),"baseline",ref,"mean",ref/len(samples))
    for span in (16,32,64):
        scored=[list(periods(h,span)) for h,x,y in samples]
        for frac in (.5,.625,.75,.8125,.875,.9375):
            for select in ("nearest","best"):
                train=[]
                for (h,x,y),candidates in zip(samples,scored):
                    if len(x)<8:continue
                    possible=[(matches,-p) for matches,p in candidates if matches>=frac*span]
                    if not possible:continue
                    _,neg=max(possible) if select=="best" else possible[0]
                    train.append((h,x,y,-neg))
                if not train:continue
                gains=[]
                for meth in ("copy","cycle","delta","cycle_delta"):
                    pred=[(x,y,predict(h,p,meth)) for h,x,y,p in train]
                    gains+= [sum(score((x[:8]+q[8:] if tail else q),y)-score(x,y) for x,y,q in pred) for tail in (True,False)]
                print("GRID",span,frac,select,len(train),"extra_rows",sum(16-len(x) for h,x,y,p in train),
                      "gains_tail_all",*gains,"modes",c.Counter(p for h,x,y,p in train).most_common(2))
