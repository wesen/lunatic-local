#!/usr/bin/env python3
"""Reproduce the baseline times from the original GB10-028 CUPTI record."""
from collections import Counter
from pathlib import Path
import gzip, hashlib, json, runpy

src = Path("ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts")
charge = runpy.run_path(str(src/"03-account.py"))["charge"]
path = src/"ring.json.gz"
print("source", path, hashlib.sha256(path.read_bytes()).hexdigest())
graphs = json.load(gzip.open(path))
name = "q4_hc_down_m1_fp8"
for width in (4, 8, 16):
    group = [g for g in graphs if g["width"] == width and g["dense"]]
    count = len(group)
    shapes = Counter()
    kernels = Counter()
    for g in group:
        current = Counter(tuple(r[3:8]) for r in g["nodes"] if r[0] == name)
        if not shapes:
            shapes = current
        assert shapes == current
        kernels.update(charge(g)[1])
    down = kernels[name] / count / 1000
    up = kernels["q4_hc_up_mix_tc"] / count / 1000
    total = sum(g["span_ns"] for g in group) / count / 1000
    nb = sum(x * 4 * 8192 * n for (x,y,z,r,s), n in shapes.items())
    print("grid_x,y,z,registers,smem", dict(shapes))
    print(f"width {width} graphs {count} average_us {total:.3f} down {down:.3f} up {up:.3f}",
          f"down_share_pct {100*down/total:.4f} max_rate_multiplier_if_free {total/(total-down):.6f}")
    print("one_copy_bytes", nb, "logical_weight_bytes", width * nb,
          "minimum_us_at_235.77_GBps", round(nb/235770,3))
