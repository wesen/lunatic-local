#!/usr/bin/env python3
"""Extract raw graph timings. Run with paths to the profiler directory and output .json.gz."""
import collections
import gzip
import json
from pathlib import Path
import re
import sqlite3
import sys

src = Path(sys.argv[1])
log = (src / "profile.txt").read_text()
assert "5/5 exact" in log
steps = []
hist = [0]*16
for line in log.splitlines():
    if "w_hist=" not in line:
        continue
    samples = json.loads(re.search(r"w_hist=(\[.*?\])", line)[1])
    n = int(re.search(r"rounds=(\d+)", line)[1])
    assert sum(samples) == n
    steps.append(n)
    hist = [x+y for x,y in zip(samples,hist)]
assert len(steps)==5, steps
d = sqlite3.connect(f"file:{src}/trace.sqlite?mode=ro",uri=True)
# Each graph launches a single ON-DEVICE speculative accept before predicting the next block.
# The five CLI requests are the last rounds after warmup. The matched histogram checks selection.
rows = d.execute("""select correlationId, min(start), max(end), count(*) from CUPTI_ACTIVITY_KIND_KERNEL
join StringIds on shortName=id where graphNodeId is not null group by correlationId
having sum(value='ink2_spec_accept_advance')=1 and sum(value='q4_df2_selector_walk')=1
order by min(start) desc limit ?""", (sum(steps),)).fetchall()[::-1]
assert len(rows)==sum(steps), (len(rows),steps)
d.execute("create temp table launches(cid int primary key)")
d.executemany("insert into launches values (?)",[(r[0],) for r in rows])
kernels = collections.defaultdict(list)
for cid,start,end,name,x,y,z,reg,smem in d.execute("""select correlationId, start, end, value,
gridX,gridY,gridZ,registersPerThread,staticSharedMemory from CUPTI_ACTIVITY_KIND_KERNEL
join launches on correlationId=cid join StringIds on shortName=id order by start, gridId"""):
    kernels[cid].append([name,start,end,x,y,z,reg,smem])
traced=[0]*16
launches=[]
for i,(cid,start,end,n) in enumerate(rows):
    nodes=kernels[cid]
    assert len(nodes)==n
    [w] = [r[3] for r in nodes if r[0] in ("ink2_vocab_argmax_stage2","ink2_argmax_stage2")]
    traced[w-1]+=1
    for r in nodes:
        r[1]-=start
        r[2]-=start
    launches.append(dict(prompt=next(j for j in range(5) if i<sum(steps[:j+1])),
                         cid=cid, start_ns=start, span_ns=end-start, width=w, nodes=nodes))
print("rounds",steps,"reported",hist,"traced",traced)
assert hist==traced
with gzip.GzipFile(sys.argv[2],"wb",mtime=0) as f:
    f.write(json.dumps(launches,separators=(",",":")).encode())
print("output node list fields: name, relative start ns, relative end ns, grid X Y Z, registers, static shared")
