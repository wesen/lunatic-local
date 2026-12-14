#!/usr/bin/env python3
"""Reuse the archived nonoverlap accounting for the three major shapes and the controller."""
from collections import Counter
from pathlib import Path
import gzip,json,runpy
root=Path(__file__).resolve().parent
base=root/"../../GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts"
graphs=json.loads(gzip.decompress((base/"01-nodes.json.gz").read_bytes()))
account=runpy.run_path(str(base/"02-nodes.py"))["account"]
# GB10-001 sustained device read probe, decimal gigabytes per second.
bw=235.77
times=Counter()
grid=Counter()
for g in graphs:
    k,c,_=account(g)
    assert c["experts"]>0
    times.update(k)
    for name,a,b,x,y,z,reg,sm in g["nodes"]:
        if name=="ink2_ctrl_up_rows8_fp8":
            assert y==144 and x==g["width"] and z in (1,3)
            grid[x,z]+=1
assert sum(grid.values())==len(graphs)*48
print("n",len(graphs),"controller grids",sorted(grid.items()))
print("scope kernel x ms")
for (side,k,x),t in times.most_common(16):
    print(side,k,x,t/len(graphs)/1e6)
observed=sum(t for (side,k,_),t in times.items() if k=="ink2_ctrl_up_rows8_fp8")/len(graphs)
# 2 gate arrays for each module, 64 fp8 (one byte) and one float scale per channel.
unique=24*4*2*2304*(64+4)
requests=sum(n*x*z*2*2304*(64+4) for (x,z),n in grid.items())/len(graphs)
span=sum(g["span_ns"] for g in graphs)/len(graphs)
print("controller distinct visit bytes",unique,"issued weights incl reuse",requests,
      "stream time ms",unique/bw/1e6,"observed ms",observed/1e6,"fraction",observed/span)
print("speedup if free",span/(span-observed),"if stream only",span/(span-observed+unique/bw))
head=12564*16*(2304+4)
print("full head bytes",head,"stream time ms",head/bw/1e6)
print("input projections byte model: 40 local and 8 global, 16 output lanes per CTA, FP8 without scale bytes")
for count,x in [(40,538),(8,542)]:
    size=count*16*x*2304
    ms=sum(t for (side,k,n),t in times.items() if side=="target" and n==x and "rows_gemm_nt128" in k)/1e6/len(graphs)
    print("x",x,"max bytes including tail tiles",size,"time ms",ms,"GB/s at max bytes",size/ms/1e6)
