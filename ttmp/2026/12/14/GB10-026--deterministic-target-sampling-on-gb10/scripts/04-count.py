#!/usr/bin/env python3
from array import array
from pathlib import Path
for p in sorted(Path(__file__).parent.glob("00-*.f32")):
    row = array("f", p.read_bytes())
    leaders = sorted((max(row[i] for base in range(4*t,len(row),1024)
                      for i in range(base, min(base+4,len(row)))) for t in range(256)),reverse=True)
    for k in [8,20,40,64,128,256]:
        lower = leaders[k-1]
        print(p.name,k,round(lower,6),sum(x>=lower for x in row))
