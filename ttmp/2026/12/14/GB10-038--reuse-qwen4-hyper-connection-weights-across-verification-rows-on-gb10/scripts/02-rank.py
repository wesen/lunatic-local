#!/usr/bin/env python3
"""Require full parity and two orders before comparing aggregate projection times."""
from collections import defaultdict
from pathlib import Path
from statistics import median
import sys

def parse(lines):
    rows=defaultdict(dict)
    for line in lines:
        if not line.startswith("TILE "):
            continue
        _, mode, width, tag, cycle, reg, nr, local, nb, exact, count, us, *values=line.split()
        assert (reg, local, exact, us)==("reg","local","exact","us")
        width, cycle=int(width),int(cycle)
        assert int(count)==(80*260+256)*width*2 and len(values)==9
        assert cycle in (0,1) and cycle not in rows[mode,width,tag]
        assert all(v>0 for v in map(float,values))
        rows[mode,width,tag][cycle]=int(nr),int(nb),median(map(float,values))
    return rows

def report(rows):
    assert len(rows)==60
    variants={tag for _,_,tag in rows}
    assert len(variants)==10
    for mode in ("stream","hot"):
        for width in (4,8,16):
            def cost(tag):
                reg, nb, a=rows[mode,width,tag][0]
                reg2, nb2, b=rows[mode,width,tag][1]
                assert reg==reg2 and nb==nb2
                return (a+b)*.5,tag,a,b,reg,nb
            ref,_,x,y,*_=cost("base")
            for avg,tag,a,b,reg,nb in sorted(cost(tag) for tag in variants):
                print(mode,width,tag,reg,nb,f"us {avg:.3f} ratios {x/a:.5f} {y/b:.5f}",
                      f"speedup {ref/avg:.5f} saved_us {ref-avg:.3f}")

if __name__=="__main__":
    report(parse(Path(sys.argv[1]).read_text().splitlines()))
