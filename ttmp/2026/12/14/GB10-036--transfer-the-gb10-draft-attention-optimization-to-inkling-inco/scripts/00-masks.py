#!/usr/bin/env python3
"""Check indexing against the unmodified CUDA loops, then bound the measured short-request saving."""
import gzip
import json
from pathlib import Path
import runpy
from statistics import mean,median

base=Path("ttmp/2026/12/13/GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts")
graphs=json.loads(gzip.decompress((base/"01-nodes.json.gz").read_bytes()))
account=runpy.run_path(str(base/"02-nodes.py"))["account"]
rows=[]
for g in graphs:
    kernel=account(g)[0]
    dt=kernel["draft","q4_df2_attn_ring",0]
    assert sum(n[0]=="q4_df2_attn_ring" for n in g["nodes"])==5
    rows.append(dt/1000)
fraction=sum(rows)*1000/sum(g["span_ns"] for g in graphs)
print("BASE",len(rows),"graph_us mean",mean(rows),"median",median(rows),
      "total_fraction",fraction,"optimistic_ratio",1/(1-fraction))
win=2048
count=8
positions=[0,1,150,1024,*range(win-count,win+count+1),8192+150,31744]
slots=[0,1,63]
for causal,heads,kv in [(True,16,2),(False,32,8)]:
    rows=0
    for pair in range(heads//2):
        kh=2*pair//(heads//kv)
        assert (2*pair+1)//(heads//kv)==kh
    for pos in positions:
        counts=[]
        for t in range(count):
            start=max(0,pos+t+1-win)
            noise=t+1 if causal else count
            expected=[(0,p%win) for p in range(start,pos)]+[(1,n) for n in range(noise)]
            # Repartition by lane group. These lists record the interval for each group in visit order.
            got=sorted((p,(0,p&(win-1)) if p<pos else (1,p-pos))
                       for group in range(16)
                       for p in range(start+group,pos+(t+1 if causal else count),16))
            assert [loc for _,loc in got]==expected
            for slot in slots:
                assert (slot*win+win)*kv*128-1<2**31
            counts.append(len(got))
            rows+=1
        if pos in (0,win-1,win,31744):
            print("MASK",heads,kv,causal,pos,counts)
    print("MATCH",rows,"rows",len(positions),"positions",heads//2,"pairs")
