#!/usr/bin/env python3
"""Join positions by history/prompt/index. Keep teacher, candidate, and independent winner distinct."""
import json, sys, gzip, random, hashlib, runpy, math, statistics as st
from pathlib import Path
from collections import Counter,defaultdict

here=Path(__file__).resolve().parent
prev=next(here.parents[1].glob("GB10-045--*/scripts"))
m=runpy.run_path(str(prev/"03-native.py"))
cases=m["fixed"]
native=m["read"](prev/"01-factors.txt.gz")
def read(path):
    b=path.read_bytes()
    if path.suffix==".gz":b=gzip.decompress(b)
    print("SOURCE",path.name,hashlib.sha256(b).hexdigest())
    return b.decode().splitlines()
def parse(path):
    d=defaultdict(dict)
    stages=defaultdict(list)
    routes=defaultdict(dict)
    done=[]
    for line in read(path):
        words=line.split()
        if not words:continue
        if words[0]=="OUT":
            _,mode,h,key,j,label,our,a,b,p_y,p_our,best,second,rank=words
            j=int(j)
            row=h,key,j
            y,n,top,bottom,r=map(int,(label,our,a,b,rank))
            lp,ln,hi,lo=map(float,(p_y,p_our,best,second))
            assert y==cases[key][h][j]
            assert n==cases[key]["prior" if h=="external" else "native"][j]
            assert n==native["MATRIX",15][row][0] and row not in d[mode]
            assert max(lp,ln)<=hi<=0 and lo<=hi and hi>lo
            assert (y==top)==(r==1)
            d[mode][row]=(top,y,n,hi-lp,hi-ln,hi-lo,lp,ln)
        elif words[0]=="DONE":done.append(words[1])
        elif words[0]=="LAYER":
            _,mode,visit,i,phase,blocks=words[:6]
            assert int(visit)==len(stages[mode])
            stages[mode].append((int(i),int(phase),int(blocks)))
        elif words[0]=="AT":
            _,mode,z,k,j,text=line.split(" ",5)
            assert int(j)==len(cases[k]["prompt"])-1+cases[k]["wrong"][0]
            route,end=json.JSONDecoder().raw_decode(text)
            assert len(route)==len(set(route))==8
            routes[mode][k,int(z)]=route
    assert done==list(d)
    for k in d:
        assert len(stages[k])==48 and stages[k]==stages[done[0]] and len(routes[k])==144
        assert d[k].keys()==native["MATRIX",15].keys()
    return d,routes

def external(path):
    v=defaultdict(dict)
    for line in read(path):
        if line.startswith(("PF ","LIVE ")):
            tag,k,h,j,y,*words=line.split()
            j=int(j)
            assert int(y)==cases[k][h][j]
            lp=json.loads(words[-1])
            top=int(max(lp,key=lp.get))
            if tag=="LIVE":assert top==int(words[0])
            v[tag][h,k,j]=top
    return v

def report(d,choices):
    allrows=list(d["fp32"])
    unique=[]
    for h,k,j in allrows:
        if h=="external" or j>cases[k]["wrong"][0]:unique.append((h,k,j))
    assert len(unique)==860
    for mode,rows in d.items():
        for arm in ("external","native","unique"):
            keys=unique if arm=="unique" else [x for x in allrows if x[0]==arm]
            print("AGREE",mode,arm,len(keys),*(f"{tag}={sum(rows[x][0]==cand[x] for x in keys)}" for tag,cand in choices.items() if all(x in cand for x in keys)))
            if arm=="external":
                disagreed=[x for x in keys if rows[x][1]!=rows[x][2]]
                assert len(disagreed)==47
                for name in ("all",*cases):
                    sub=[rows[x] for x in disagreed if name=="all" or x[1]==name]
                    y=sum(top==label for top,label,*_ in sub)
                    n=sum(top==ours for top,_,ours,*_ in sub)
                    print("DISPUTED",mode,name,len(sub),"spec",y,"ours",n,"other",len(sub)-n-y,
                          "avg_regret_spec",st.mean(r[3] for r in sub),"avg_regret_ours",st.mean(r[4] for r in sub))
                for k,v in cases.items():
                    print("FIRST",mode,k,*rows["external",k,v["wrong"][0]][:6])
            if arm=="unique":
                own=choices["ours"]
                for tag in ("PF","LIVE"):
                    if tag not in choices:continue
                    alt=choices[tag]
                    neither=sum(rows[x][0] not in (own[x],alt[x]) for x in keys if own[x]!=alt[x])
                    print("SPLIT",mode,tag,"disputed",sum(own[x]!=alt[x] for x in keys),
                        "ours",sum(rows[x][0]==own[x]!=alt[x] for x in keys),
                        "vllm",sum(rows[x][0]==alt[x]!=own[x] for x in keys),"other",neither)
        same=[(rows[h,k,j],rows["native",k,j]) for h,k,j in allrows if h=="external" and j<=cases[k]["wrong"][0]]
        print("DUPLICATE",mode,len(same),"argmax_changed",sum(a[0]!=b[0] for a,b in same),
              "max_gap_change",max(abs(a[5]-b[5]) for a,b in same))
    for k in ("all",*cases):
        keys=[x for x in unique if k=="all" or x[1]==k]
        for label,cand in choices.items():
            if not all(x in cand for x in keys):continue
            bad=[x for x in keys if d["fp32"][x][0]!=cand[x]]
            margins=[d["fp32"][x][5] for x in bad]
            print("MARGIN",k,label,len(bad),"of",len(keys),"mean",st.mean(margins) if margins else 0,"max",max(margins,default=0))
    for mode in ("bf","aq","both"):
        if mode not in d:continue
        for k in cases:
            a=routes["fp32"]
            b=routes[mode]
            mismatched=[i for i in range(48) if set(a[k,i])!=set(b[k,i])]
            print("ROUTES",mode,k,"visits_changed",len(mismatched),"first",min(mismatched,default="-"),
                  "assignments_common",sum(len(set(a[k,i])&set(b[k,i])) for i in range(48)),"of",48*8)

if __name__=="__main__":
    d,routes=parse(Path(sys.argv[1]))
    choices={label:{k:v[0] for k,v in native["MATRIX",mask].items()} for label,mask in [("ours",15),("ours_bf",0)]}
    choices["spec"]={k:v[1] for k,v in d["fp32"].items() if k[0]=="external"}
    choices.update(external(Path(sys.argv[2]) if len(sys.argv)>2 else prev/"02-pilot.txt"))
    choices.update({mode:{k:v[0] for k,v in info.items()} for mode,info in d.items() if mode!="fp32"})
    report(d,choices)
