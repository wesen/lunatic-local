#!/usr/bin/env python3
"""Relative vector errors and selected expert agreement. No arbitrary tolerances."""
import sys,gzip,math,statistics as st
from collections import defaultdict
from pathlib import Path
def load(f):
    x=Path(f).read_bytes()
    return (gzip.decompress(x) if f.endswith('.gz') else x).decode().splitlines()
def parse(files):
    d=defaultdict(lambda:defaultdict(dict))
    routes=defaultdict(dict)
    done=[]
    for file in files:
        for s in load(file):
            row=s.split()
            if s.startswith("DIFF "):
                _,tag,v,k,n,*val=row
                v=int(v)
                m=list(map(float,val))
                assert len(m)==18 and k not in d[tag][v]
                d[tag][v][k]=[m[i:i+6] for i in (0,6,12)]
            elif s.startswith("ROUTE "):
                _,tag,v,*val=row
                routes[tag][int(v)]=list(map(int,val[:3]))
            elif s.startswith("END "):done.append(row[1])
    assert list(d)==done, (list(d),done)
    assert all(len(d[k])==48==len(routes[k]) for k in d)
    return d,routes
def rel(x):
    a,b,s,m,e,ab=x
    return math.sqrt(s/a) if a else (float("inf") if s else 0)
def table(d,routes):
    for tag,t in d.items():
        keys=list(t[0])
        print("TAG",tag,"relative L2 error by visit. pf 44 rows, step 4 rows, disputed 1 row.")
        print("COLUMNS","visit","part",*keys,"shared_of_384")
        for v,stats in t.items():
            assert list(stats)==keys
            for i,kind in enumerate(("pf","step","last")):
                print(v,kind,*[f"{rel(stats[k][i]):.7g}" for k in keys],routes[tag][v][2])
        for i,kind in enumerate(("pf","step","last")):
            for k in keys:
                vs=[rel(stats[k][i]) for stats in t.values()]
                print("OP",tag,kind,k,"min",min(vs),"median",st.median(vs),"max",max(vs),"worst",vs.index(max(vs)))
        print("ROUTES",tag,*(sum(q[i] for q in routes[tag].values()) for i in range(3)),"of",48*44,48*4,48*48*8)
if __name__=="__main__":table(*parse(sys.argv[1:]))
