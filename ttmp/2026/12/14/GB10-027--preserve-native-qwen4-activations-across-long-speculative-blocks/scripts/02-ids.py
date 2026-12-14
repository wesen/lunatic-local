#!/usr/bin/env python3
from pathlib import Path
import runpy
here=Path(__file__).resolve().parent
src=here.parents[2]/"13"/"GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10"/"scripts"
read=runpy.run_path(str(src/"03-analysis.py"))["read"]
p,out,*_=read(here.parents[2]/"13"/"GB10-024--seeded-speculative-qwen4-sampling-on-gb10"/"scripts/03-long.txt")["baseline"]["plain"]["structured"]
assert len(p)==150
(here/"02-ids.txt").write_text(" ".join(map(str,(p+out)[:2035+16]))+"\n")
