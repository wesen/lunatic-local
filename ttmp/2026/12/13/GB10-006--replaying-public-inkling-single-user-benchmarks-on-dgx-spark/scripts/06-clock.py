#!/usr/bin/env python3
"""Change just the endpoint and aggregation on the recorded native streams."""
from collections import defaultdict
from pathlib import Path
import runpy
import statistics as s

read=runpy.run_path(str(Path(__file__).with_name("03-summary.py")))["read"]
for name in ("plain","dspark","df2"):
    rows=read(f"02-{name}.txt")
    reporting=defaultdict(list)
    last=defaultdict(list)
    gaps=[]
    for r in rows:
        n=r["usage"]["completion_tokens"]
        t=r["times_ns"]
        assert t[-1]>t[0]
        reporting[r["category"]].append(r["published_rounding"])
        last[r["category"]].append(round((n-1)*1e9/(t[-1]-t[0]),1))
        gaps.append((r["end_ns"]-t[-1])/1e6)
    print(name,"total_duration_s",sum(r["end_ns"] for r in rows)/1e9,
          "total_visible_per_s",sum(r["usage"]["completion_tokens"] for r in rows)*1e9/sum(r["end_ns"] for r in rows),
          "category_done",s.mean(map(s.median,reporting.values())),
          "category_last",s.mean(map(s.median,last.values())),
          "pooled_done",s.median(r["published_rounding"] for r in rows),
          "tail_median_ms",s.median(gaps),"tail_max_ms",max(gaps))
    print("last", {k:s.median(v) for k,v in last.items()})
    print("decode_ratio",sum(r["usage"]["completion_tokens"]-1 for r in rows)*1e9/sum(r["end_ns"]-r["times_ns"][0] for r in rows))
