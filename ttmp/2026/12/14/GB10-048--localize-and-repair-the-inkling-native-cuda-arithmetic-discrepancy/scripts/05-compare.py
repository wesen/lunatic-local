#!/usr/bin/env python3
"""Evaluate the change on both archived histories. Compare candidates at fixed reference probabilities."""
from pathlib import Path
import sys,runpy,statistics as st
here=Path(__file__).resolve().parent
s45=next(here.parents[1].glob("GB10-045--*/scripts"))
s46=next(here.parents[1].glob("GB10-046--*/scripts"))
r=runpy.run_path(str(s46/"03-reduce.py"))
native=runpy.run_path(str(s45/"03-native.py"))
q=r["cases"]
d,_=r["parse"](s46/"02-all.txt.gz")
new=native["read"](Path(sys.argv[1]))
assert new["MATRIX",15]==new["CONTROL",15]
print("CONTROL 960 identical rows with taps on and off")
ext=r["external"](Path(sys.argv[2]) if len(sys.argv)>2 else s45/"02-pilot.txt")
scores={name:{x:s[0] for x,s in data["MATRIX",mask].items()}
        for mask in (15,0) for name,data in [(f"old{mask}",r["native"]),(f"fix{mask}",new)]}
scores.update(ext)
assert all(c.keys()==d["fp32"].keys() for c in scores.values())
keys=[x for x in d["fp32"] if x[0]=="external" or x[2]>q[x[1]]["wrong"][0]]
assert len(keys)==860
for name,c in scores.items():
    same=[(k,j) for k,v in q.items() for j in range(v["wrong"][0]+1)]
    assert all(c["external",k,j]==c["native",k,j] for k,j in same)
    print("DUPLICATES",name,len(same))
for label in ("all","code","math","prose","external","native"):
    xs=keys if label=="all" else [x for x in (d["fp32"] if label in ("external","native") else keys) if label in x[:2]]
    for mode,rows in d.items():
        print("AGREE",label,mode,len(xs),*(f"{name}={sum(c[x]==rows[x][0] for x in xs)}" for name,c in scores.items()))
    if label=="external":print("ARCHIVE_SPEC",*(f"{name}={sum(c[x]==d['fp32'][x][1] for x in xs)}" for name,c in scores.items()))
    for name,c in scores.items():
        ref=d["fp32"]
        missed=[x for x in xs if c[x]!=ref[x][0]]
        margins=[ref[x][5] for x in missed]
        print("GAP",label,name,len(missed),"mean",st.mean(margins) if margins else 0.,"max",max(margins,default=0.))
    for a,b in [("fix15","old15"),("fix0","old0"),("fix15","PF"),("fix0","PF"),("fix15","fix0")]+([("fix15","LIVE")] if "LIVE" in scores else []):
        left,right=scores[a],scores[b]
        diff=[x for x in xs if left[x]!=right[x]]
        l=sum(left[x]==d["fp32"][x][0] for x in diff)
        rr=sum(right[x]==d["fp32"][x][0] for x in diff)
        print("PAIR",label,a,b,len(diff),l,rr,len(diff)-l-rr)
for name,v in q.items():
    row="external",name,v["wrong"][0]
    print("FIRST",name,row[2],"ref",d["fp32"][row][0],*(f"{a}={s[row]}" for a,s in scores.items()))
