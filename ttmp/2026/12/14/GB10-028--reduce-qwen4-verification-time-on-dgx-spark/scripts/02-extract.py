#!/usr/bin/env python3
"""Read Nsight SQLite as in GB10-007/01-extract.py. Match every graph to the actual block log."""
import collections
import gzip
import json
from pathlib import Path
import sqlite3
import sys

src=Path(sys.argv[1])
logs=(src/"profile.txt").read_text().splitlines()
steps=[]
vectors=[]
for line in logs:
    if line.startswith("VERIFY "):
        _,emitted,w,prod,pos,dense=line.split()
        steps.append((int(emitted),int(w),int(prod),int(pos),dense=="true"))
    if line.startswith("METRIC draft"):
        _,_,name,n,tps,rnd,accepted,drafted=line.split()
        assert int(rnd.split("=")[1])==len(steps)
        assert int(accepted.split("=")[1])==sum(p-1 for _,_,p,_,_ in steps)
        assert int(drafted.split("=")[1])==sum(w-1 for _,w,_,_,_ in steps)
        summary=[v for v in steps if v[1] in (4,8,12,16)]
        print(name,n,"rounds",len(steps),"graph",len(summary))
        for x in summary:vectors.append((name,*x))
        steps=[]
assert not steps and vectors
d=sqlite3.connect(f"file:{src}/trace.sqlite?mode=ro",uri=True)
rows=d.execute("""select correlationId,min(start),max(end),count(*) from CUPTI_ACTIVITY_KIND_KERNEL
join StringIds on shortName=id where graphNodeId is not null group by correlationId
having sum(value='q4_df2_accept_advance')=1 and sum(value='q4_df2_selector_walk')=1
order by min(start)""").fetchall()
print(len(rows),"matched graphs",len(vectors),"expected")
assert len(rows)==len(vectors)
d.execute("create temp table launches(cid int primary key)")
d.executemany("insert into launches values (?)",[(r[0],) for r in rows])
kernels=collections.defaultdict(list)
for cid,start,end,name,x,y,z,reg,smem in d.execute("""select correlationId,start,end,value,
gridX,gridY,gridZ,registersPerThread,staticSharedMemory from CUPTI_ACTIVITY_KIND_KERNEL
join launches on correlationId=cid join StringIds on shortName=id order by start,gridId"""):
    kernels[cid].append([name,start,end,x,y,z,reg,smem])
launches=[]
for (cid,start,end,n),(case,emitted,w,prod,pos,dense) in zip(rows,vectors):
    nodes=kernels[cid]
    assert len(nodes)==n
    widths={r[5] for r in nodes if r[0]=="q4_hc_down_m1_fp8"}
    assert widths=={w},(widths,w)
    for r in nodes:
        r[1]-=start
        r[2]-=start
    launches.append(dict(prompt=case,cid=cid,start_ns=start,span_ns=end-start,width=w,
                       emitted=emitted,produced=prod,pos=pos,dense=dense,nodes=nodes))
with gzip.GzipFile(sys.argv[2],"wb",mtime=0) as fd:
    fd.write(json.dumps(launches,separators=(",",":")).encode())
print("graphs",len(launches),"nodes",sum(len(g["nodes"]) for g in launches))
print("node list fields: name, relative start ns, relative end ns, grid X Y Z, registers, static shared")
