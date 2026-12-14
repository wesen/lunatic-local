#!/usr/bin/env python3
"""Retain the old hypothesis test and localize prefill, cross-API and slot differences."""
from pathlib import Path
import runpy
r=runpy.run_path(str(Path(__file__).with_name("02-compare.py")))
read=r["read"]

def pools(buf):
    count=len(buf)//130
    return [buf[128*i:128*i+128]+buf[128*count+2*i:128*count+2*i+2] for i in range(count)]

for n in sorted(r["lengths"]):
    for step in ("","-post"):
        fixed,arrays=read("post",1,n,step)
        for variant,num in [("pre",1),("pre",2),("post",2)]:
            other,compared=read(variant,num,n,step)
            seen=[]
            count=0
            for a,b in zip(arrays,compared,strict=True):
                assert len(a)==len(b)
                count+=sum(x!=y for x,y in zip(a,b))
                seen.append([i for i,(u,v) in enumerate(zip(pools(a),pools(b),strict=True)) if u!=v])
            match=other==fixed if step else all(x==fixed[0] for x in other)
            print("POOL",n,step or "prefill",variant,num,"ids",match,
                  "bytes",count,"of",sum(map(len,arrays)),"bad_groups",
                  sum(map(len,seen)),"first",min((min(x) for x in seen if x),default=None),
                  "last",max((max(x) for x in seen if x),default=None))
            if variant=="post" or (num==1 and not step):
                assert match and not any(seen)
            if num==1 and step and variant=="pre":
                print("FIRST_NEW", n//4, "bad_groups_by_layer", [len(x) for x in seen],
                      "outside_partial", sum(i!=n//4 for x in seen for i in x))
