#!/usr/bin/env python3
"""Recover real indexer geometry from GB10-028, then count capacity-dependent launches."""
from collections import Counter,defaultdict
from pathlib import Path
import gzip,hashlib,json,runpy

source=Path("ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts")
path=source/"ring.json.gz"
print(path,hashlib.sha256(path.read_bytes()).hexdigest())
charge=runpy.run_path(str(source/"03-account.py"))["charge"]
graphs=json.load(gzip.open(path))
records=defaultdict(list)
score="q4_qsa_indexer_score"
topk="q4_qsa_indexer_topk"
for g in graphs:
    if g["dense"]:
        assert all(a[0] not in (score,topk) for a in g["nodes"])
        continue
    shapes=Counter(tuple(r[3:6]) for r in g["nodes"] if r[0]==score)
    assert sum(shapes.values())==sum(1 for r in g["nodes"] if r[0]==topk)
    records[g["width"]].append((g,shapes,charge(g)[1]))
for m,group in sorted(records.items()):
    n=len(group)
    grid=group[0][1]
    assert all(row[1]==grid for row in group)
    print("GRAPH",m,n,"grid",dict(grid),
          "us_per_graph",*(round(sum(r[2][k] for r in group)/n/1e3,3) for k in (score,topk)))
print("ctx width last_visible 8pool_blocks_per_layer visible_upper_bound useful_pct full_q_stage_bytes")
for ctx in (16384,131072):
    for m in (4,8,16):
        for length in (2052,8192,16384,32768,65536,ctx):
            if length>ctx or (length==ctx and ctx==16384):
                continue
            launches=(ctx+31)//32*m
            visible=sum((i//4+7)//8 for i in range(length-m+1,length+1) if i//4>512)
            active=sum(i//4>512 for i in range(length-m+1,length+1))
            staged=(ctx+31)//32*active*4*128*2
            print(ctx,m,length,launches,visible,round(100*visible/launches,3),staged)
