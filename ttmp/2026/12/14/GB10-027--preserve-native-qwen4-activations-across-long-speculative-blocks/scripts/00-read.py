#!/usr/bin/env python3
"""Select the JSONL pass. It follows a warmup whose temporary rows the next draft overwrote."""
import sys
from pathlib import Path
from collections import Counter
rows={}
for line in Path(sys.argv[1]).read_text().splitlines():
    if not line.startswith('STATE '):continue
    row=list(map(int,line.split()[1:7]))
    i,pos,start,j,w,n=row
    if i==1:rows.clear()
    assert start+j==i
    assert i==len(rows)+1
    rows[i]=(pos,start,j,w,n)
print("N",len(rows),"all equal",sum(r[4]==0 for r in rows.values()))
print("start",rows[1],"last",rows[len(rows)])
print("(width,equal)",sorted(Counter((r[3],r[4]==0) for r in rows.values()).items()))
bad=[i for i,r in rows.items() if r[4]!=0]
print("first",bad[:5])
if bad:
    for i in range(max(1,bad[0]-3),min(len(rows)+1,bad[0]+14)):
        print(i,*rows[i])
print("runs")
for i,(p,s,j,w,n) in rows.items():
    if i==1 or (rows[i-1][4]==0)!=(n==0):print("boundary",i,p,s,j,w,n)
