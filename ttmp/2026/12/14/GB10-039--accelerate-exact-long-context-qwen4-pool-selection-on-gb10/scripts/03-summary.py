#!/usr/bin/env python3
"""Summarize non-sanitized event rows. Require independent host-order checks for every case."""
from collections import defaultdict
from pathlib import Path
from statistics import median, geometric_mean
import sys

def load(text,arms=19):
    samples=defaultdict(dict)
    exact=set()
    for line in text.splitlines():
        f=line.split()
        if not f:continue
        if f[0]=="TIME" and len(f)>11:
            _,m,n,arm,r,nr,s,smem,l,local,us,*v=f
            assert [r,s,l,us]==["regs","smem","local","us"] and len(v)==9
            row=samples[int(m),int(n)]
            assert arm not in row
            row[arm]=median(map(float,v))
        elif f[0]=="EXACT":
            m,n,kind,words=map(int,f[1:])
            assert words==m*2052
            exact.add((m,n,kind))
    expected={(m,n,k) for m in (1,4,8,16) for n in (2048,2052,2063,8192,16384,32768,65536,131072)
              for k in (range(4) if n in (2063,8192,131072) else [0])}
    assert exact==expected
    assert len(samples)==20 and all(len(row)==arms for row in samples.values())
    print("samples",len(samples),"exact",len(exact))
    return samples

def report(samples):
    for op in ("score","top"):
        arms=sorted(k for k in next(iter(samples.values())) if k.startswith(op))
        base=op+"_base"
        print("US",op,*arms)
        for key,r in sorted(samples.items()):
            best=min(arms,key=r.get)
            print("GRID",op,*key,*(r[k] for k in arms),"best",best,"gain",round(r[base]/r[best],5))
        for group in ((1,),(4,8,16)):
            records=[r for (m,n),r in samples.items() if m in group]
            for k in arms:
                ratios=[r[base]/r[k] for r in records]
                print("RATIO",op,group,k,"geomean",round(geometric_mean(ratios),4),
                      "min",round(min(ratios),4),"max",round(max(ratios),4))

if __name__=="__main__":
    report(load(Path(sys.argv[1]).read_text()))
