#!/usr/bin/env python3
"""Validate paired trajectories and pool time over the actual generated interval counts."""
from pathlib import Path
from collections import defaultdict
import gzip,hashlib,runpy,sys
d=Path(__file__).resolve().parent
api=runpy.run_path(str(d/"02-analyze.py"))

def read(path):
    index={}
    arm=None
    stream=gzip.open(path,"rt") if path.suffix==".gz" else path.open()
    with stream:
        for line in stream:
            if line.startswith("TRIAL "):
                assert arm is None
                _,suite,arm,mode=line.split()
                assert arm not in index and mode==("fill" if arm.startswith("a") else "adapt")
                index[arm]=[]
            elif line.startswith("ENDTRIAL"):
                assert arm
                arm=None
            elif arm:
                api["add_case"](index[arm],line)
    assert arm is None and list(index)==["a1","b1","b2","a2"]
    assert suite in ("short","long")
    assert len(index["a1"])==(16 if suite=="short" else 3)
    assert index["a1"][0]["kind"]=="warmup" and index["a1"][0]["limit"]==8
    for original in index["a1"][1:]:
        assert original["limit"]==(1024 if suite=="short" else 16384)
    return suite,index

def metrics(rows):
    n=sum(r["n"]-1 for r in rows)
    wall=sum(r["wall"] for r in rows)
    seconds=sum(r["verify"] for r in rows)
    rounds=sum(r["rounds"] for r in rows)
    return n/wall,n/seconds,n/rounds,1000*seconds/rounds

def validate(index):
    for key,rows in index.items():
        for ref,row in zip(index["a1"],rows,strict=True):
            i=api["compare"](ref,row)
            assert i==-1,(key,ref["name"],i)
        print("TRIAL",key,"matched_with_warmup",len(rows),api["summarize"](rows[1:]))
    for a,b in [("a1","b1"),("a2","b2")]:
        left,right=metrics(index[a][1:]),metrics(index[b][1:])
        print("PAIR",a,b,"pct_change_wall_rate",100*(right[0]/left[0]-1),
              "pct_change_loop_rate",100*(right[1]/left[1]-1))
    for mode,keys in [("fill",("a1","a2")),("adapt",("b1","b2"))]:
        groups=defaultdict(list)
        for k in keys:
            for r in index[k][1:]:
                for g in ("overall",r["kind"],r["name"]):
                    groups[g].append(r)
        for name,items in sorted(groups.items()):
            print("POOL",mode,name,*[round(x,6) for x in metrics(items)])
        print("MEANING mode name intervals_per_wall_s intervals_per_loop_s delivered_per_round ms_per_round")

if __name__=="__main__":
    for path in map(Path,sys.argv[1:]):
        print("SHA",hashlib.sha256(path.read_bytes()).hexdigest(),path.name)
        suite,table=read(path)
        print("SUITE",suite)
        validate(table)
