#!/usr/bin/env python3
"""Compare the time equivalent of omitted Q6_K code bytes with observed token latency."""
from pathlib import Path
from statistics import median
import re
import runpy

d=Path(__file__).resolve().parent
day=d.parents[1]
reader=runpy.run_path(str(day/"GB10-011--gb10-validation-across-cuda-model-families"/"scripts/10-direct.py"))
measure=reader["reduce_direct"](d/"05-screen.txt")
full,screened=[median(tg for _,tg in measure[key,512]) for key in ("full","screened")]
line=(day/"GB10-001--gb10-decode-kernel-study"/"scripts/07-results.txt").read_text().splitlines()[0]
bps=median(map(float,line.split("GB/s ")[1].split()))*1e9
shape=(day/"GB10-014--tied-qwen-output-projections-on-cuda"/"scripts/01-dense.txt").read_text()
match=re.search(r"token_embd.weight gguf=Some\(\(\[(\d+), (\d+)\], 14, (\d+)\)\)",shape)
cols,rows,raw=map(int,match.groups())
blocks=cols*rows//256
assert blocks*210==raw
# Raw Q6_K block = 192 code bytes and 18 bytes of metadata per 256 weights.
elided=blocks*64
print("input",cols,rows,"blocks",blocks,"raw",raw,"screen",raw-elided,"elided",elided)
print("stream_gb_s",bps/1e9,"read_only_ms",1000*elided/bps)
print("gain_pct",100*(screened/full-1),"full_ms",1000/full,"screened_ms",1000/screened,
      "difference_ms",1000/full-1000/screened)
print("pairs_pct",[100*(x[1]/y[1]-1) for x,y in zip(measure["screened",512],measure["full",512])])
import json
control=(d/"02-llama.txt").read_text()
meta=json.JSONDecoder().raw_decode(control[control.index("[\n  {"):])[0][0]
model_bytes=meta["model_size"]
# Whole-model size less skipped planes as a weight-volume proxy, not a DRAM counter.
for k,bytes_per_token,rate in [("full",model_bytes,full),("screened",model_bytes-elided,screened)]:
    print(k,"weight_proxy",bytes_per_token,"weight_only_gb_s",bytes_per_token*rate/1e9,
          "read_only_rate",bps/bytes_per_token)
