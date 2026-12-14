#!/usr/bin/env python3
"""Separate FP32 and BF16 equality from replay-weighted warm microseconds per round."""
from pathlib import Path
import statistics, gzip, json, collections
here=Path(__file__).resolve().parent
trace=here/"../../GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts/01-nodes.json.gz"
graphs=json.loads(gzip.decompress(trace.read_bytes()))
grids=collections.Counter((z,x) for g in graphs for name,a,b,x,y,z,r,s in g["nodes"] if name=="ink2_ctrl_up_rows8_fp8")
assert sum(grids.values())==48*len(graphs)
times=collections.defaultdict(list)
status=collections.defaultdict(list)
for line in (here/"02-ctrl.txt").read_text().splitlines():
    row=line.split()
    if row[0]=="US":
        _,mods,t,mode,rep,val=row
        times[int(mods),int(t),int(mode)].append(float(val))
    if row[0]=="CHECK":
        _,mods,t,mode,fp,bf,n=row
        status[int(mode)].append(tuple(map(int,[fp,bf,n])))
modes=(0,1,2,4)
assert len(times)==80 and all(len(v)==4 for v in times.values())
print("mode cases fp32_different bf16_different scalars_per_precision median_us_per_weighted_round")
def cost(m,rep=None):
    return sum(count*(statistics.median(times[z,t,m]) if rep is None else times[z,t,m][rep]) for (z,t),count in grids.items())/len(graphs)
for mode in modes:
    rows=status[mode]
    print(mode,len(rows),*map(sum,zip(*rows)),cost(mode),[round(cost(mode,i),3) for i in range(4)])
print("modules width calls median_us [reference weight-once group2 group4]")
for z,t in sorted(set((z,t) for z,t,m in times)):
    print(z,t,grids[z,t],*[round(statistics.median(times[z,t,m]),4) for m in modes])
print("graph mean ms",statistics.mean(g["span_ns"] for g in graphs)/1e6)
print("best by grid for exact grouping",sum(n*min(statistics.median(times[z,t,m]) for m in (0,2,4)) for (z,t),n in grids.items())/len(graphs))
