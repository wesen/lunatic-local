#!/usr/bin/env python3
"""Compare greedy predictions only while histories are identical. Distinguish prefill and decode."""
from pathlib import Path
import runpy,sys,json,gzip,hashlib,statistics
here=Path(__file__).resolve().parent
m=runpy.run_path(str(here/"03-native.py"))
fixed=m["fixed"]
native=m["read"](here/"01-factors.txt.gz")["MATRIX",15]

def prefix(a,b):
    assert len(a)==len(b)
    return next((j for j,(x,y) in enumerate(zip(a,b)) if x!=y),len(a))

def parse(file,kind):
    path=Path(file)
    text=path.read_bytes()
    if path.suffix==".gz":text=gzip.decompress(text)
    print("RAW",kind,hashlib.sha256(text).hexdigest())
    free={}
    lp={}
    pf={}
    live={}
    probes={}
    result=None
    for line in text.decode().splitlines():
        if not line.strip():continue
        t,*f=line.split()
        if t=="MODE":assert f==[kind]
        if t in ("PILOT_END","END"):
            assert f==[kind]
            result=t
        if t=="FREE":
            name,s=f
            assert name not in free
            free[name]=json.loads(s)
            assert len(free[name])==len(fixed[name]["external"])
        if t=="FREE_LP":
            name,s,scores=f
            ids=json.loads(s)
            lp[name]=[{int(k):v for k,v in d.items()} for d in json.loads(scores)]
            assert len(ids)==len(lp[name])==len(free[name])
            assert ids==free[name], (kind,name,prefix(ids,free[name]))
            for label,d in zip(ids,lp[name]):
                assert d[label]==max(d.values()),(label,d)
        if t in ("PF","LIVE"):
            name,h,j,y,*more=f
            key=h,name,int(j)
            assert int(y)==fixed[name][h][int(j)]
            d={int(k):v for k,v in json.loads(more[-1]).items()}
            store=pf if t=="PF" else live
            assert key not in store
            if t=="LIVE":assert d[int(more[0])]==max(d.values())
            if t=="PF":assert int(y) in d
            store[key]=d
        if t in ("PROBE","PREFILL_PROBE"):probes[t]=line
    assert result and free.keys()==lp.keys()==fixed.keys()
    print(kind,"temperature 0 logprobs did not change",sum(map(len,free.values())),"free IDs")
    for tag,row in probes.items():print(kind,row)
    return free,lp,pf,live,result

def order(d):return sorted(d,key=lambda k:-d[k])
def report(k,d):return [(i,d[i]) for i in order(d)[:k]]
ordinary,plain_lp,pf,live,end=parse(sys.argv[1],"ordinary")
draft,draft_lp,_,_,_=parse(sys.argv[2],"spec")
assert set(pf)==set(native)
if end=="END":assert set(live)==set(native)
print("name prefix(draft,archive) prefix(plain,draft) prefix(draft,local) prefix(plain,local)")
for k,d in fixed.items():
    x,y=ordinary[k],draft[k]
    i=prefix(y,d["external"])
    j=prefix(x,y)
    m=prefix(y,d["native"])
    print(k,i,j,m,prefix(x,d["native"]))
    assert i==len(y)
    for p in sorted({m,j}):
        if p==len(y):continue
        key="external",k,p
        ref=native[key]
        print("SHARED",k,p,"native_forced",ref[0],"native_gap_vs_draft",ref[3],"vLLM_spec",report(2,draft_lp[k][p]),
              "vLLM_plain",report(2,plain_lp[k][p]),"vLLM_prompt",report(2,pf[key]),"vLLM_last",report(2,live.get(key,{})))
        assert p<=j
for h in ("external","native"):
    keys=[k for k in pf if k[0]==h]
    assert len(keys)==480
    for tag,src in (("PROMPT",pf),("LAST",live)):
        if not src:continue
        labels={k:fixed[k[1]][h][k[2]] for k in keys}
        candidates={k:order(src[k])[0] for k in keys}
        eligible=[k for k in keys if labels[k] in src[k] and k[2]!=0]
        print(h,tag,"rows",len(keys),"label_match",sum(candidates[k]==labels[k] for k in keys),
              "native_match",sum(candidates[k]==native[k][0] for k in keys),
              "prompt_match",sum(candidates[k]==order(pf[k])[0] for k in keys),
              "tied",sum(list(src[k].values()).count(max(src[k].values()))>1 for k in keys),
              "covered_nll",len(eligible),-statistics.mean(src[k][labels[k]] for k in eligible))
        if h=="external":
            disagreed=[k for k in keys if native[k][0]!=labels[k]]
            print(tag,"where native != old spec",len(disagreed),
                  "favors native",sum(candidates[k]==native[k][0] for k in disagreed),
                  "favors spec",sum(candidates[k]==labels[k] for k in disagreed))
print("PASS comparisons restricted to the common autoregressive prefix or a forced row")
