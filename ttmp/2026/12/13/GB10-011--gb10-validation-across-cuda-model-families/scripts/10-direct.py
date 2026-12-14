#!/usr/bin/env python3
"""Reduce perf_qwen35 or perf_flint direct runs, the llama-bench control without mixing the clocks."""
from collections import defaultdict
from pathlib import Path
from statistics import median
import json
import re
import sys

def reduce_direct(path):
    print("DIRECT", path.name)
    groups = defaultdict(list)
    mode = "release"
    for line in path.read_text().splitlines():
        if line.startswith("MODE "):
            mode = line.split()[1]
        m = re.match(r"^(?:Qwen35|Flint) CUDA .*prompt=(\d+) tok -> pf=([\d.]+) t/s .*tg128=([\d.]+) t/s",line)
        if m:
            n, pp, tg = m.groups()
            groups[mode, int(n)].append((float(pp), float(tg)))
    assert groups
    for (mode,n), rows in sorted(groups.items()):
        pp,tg = zip(*rows)
        print(mode, "n", n, "pp", list(pp), "tg", list(tg), "medians", median(pp), median(tg))
    return groups

def reduce_ref(path):
    data=path.read_text()
    raw, _ = json.JSONDecoder().raw_decode(data[data.index("[\n  {"):])
    print("CONTROL", path.name)
    for r in raw:
        print("pp", r["n_prompt"], "tg",r["n_gen"],"mean",r["avg_ts"], "sd",r["stddev_ts"],
              "median", median(r["samples_ts"]), "repeats",len(r["samples_ts"]))

if __name__ == "__main__":
    for filename in sys.argv[1:]:
        path=Path(filename)
        if "llama" in path.name:
            reduce_ref(path)
        else:
            reduce_direct(path)
