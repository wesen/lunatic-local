"""Recover the benchmark observables. No generated token IDs are printed."""
import json
from collections import Counter
from pathlib import Path

path, = Path("ttmp/2026/12/19").glob("DC-002*/scripts/compiled.log")
counts = Counter()
for line in path.read_text().splitlines():
    if not line.startswith("TRACE "):
        continue
    for r in json.loads(line[6:])["rounds"]:
        counts["rounds"] += 1
        counts["clamped"] += r["width"] < r["requested"]
        counts["direct"] += not r["graph"]
        counts["partial"] += r["produced"] > r["delivered"]
        counts["unreported"] += r["produced"] - r["delivered"]
        if r["forced"]:
            counts["forced"] += 1
            counts["forced_partial"] += r["produced"] > r["delivered"]
        assert r["matched"] + 1 == r["produced"]
        assert r["next_position"] - r["position"] == r["retained_inputs"]
        assert 1 <= r["delivered"] <= r["produced"] <= r["width"]
print(dict(counts))
