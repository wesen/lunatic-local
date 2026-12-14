#!/usr/bin/env python3
"""Extract per-launch presence cost from the saved mixed-workload Nsight tables."""
import csv
import hashlib
from pathlib import Path

runs = Path(__file__).resolve().parents[3] / "14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark" / "scripts/runs"
print("variant calls total_ms mean_us median_us min_us max_us all_kernels_ms share_pct")
for variant in ("base","ring"):
    path = runs / variant / "summary.csv"
    print("SHA256",hashlib.sha256(path.read_bytes()).hexdigest(),path.name)
    with path.open() as f:
        # Nsight prints diagnostic messages before the column header.
        while True:
            line = next(f)
            if line.startswith("Time (%),"):break
        headers = next(csv.reader([line]))
        data = list(csv.DictReader(f,fieldnames=headers))
    whole = sum(int(row["Total Time (ns)"]) for row in data)
    [item] = [row for row in data if row["Name"]=="q4_apply_presence"]
    calls = int(item["Instances"])
    ns = int(item["Total Time (ns)"])
    print(variant,calls,ns/1e6,round(ns/(1000*calls),6),
          *(int(float(item[key+" (ns)"]))/1000 for key in ("Med","Min","Max")),
          round(whole/1e6,6),round(100*ns/whole,6))
