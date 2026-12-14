#!/usr/bin/env python3
"""Write UTF-8 messages without modifying a single byte of their decoded text."""
from pathlib import Path
from hashlib import sha256
import json
import sys

p, out = map(Path, sys.argv[1:])
assert sha256(p.read_bytes()).hexdigest() == "394ae5f1a969e366246367178eaffa8dd6b5e6c82434c8e2ae51506beb522f51"
d = json.loads(p.read_bytes())
out.mkdir(exist_ok=True)
seed = d["seed"]
rows = []
for k in [d["warmup"], *dict.fromkeys(n for _, n, _ in sorted(d["jobs"]))]:
    f = d["fixtures"][k]
    msgs = f["messages"]
    assert [m["role"] for m in msgs] in (["user"], ["system", "user"])
    for m in msgs:
        assert set(m) == {"content", "role"}
        (out / (k+"-"+m["role"])).write_bytes(m["content"].encode())
    seeds = [s for _, n, s in sorted(d["jobs"]) if n == k]
    if not seeds:
        assert k == d["warmup"]
        seeds = [seed] * 5
    assert len(seeds) == 5 and seeds[0] == seed
    row = [k, f["category"], "high" if f["thinking"] else "off", len(msgs), f["max_tokens"], *seeds]
    rows.append("\t".join(map(str, row)))
    print("INPUT", *row)
assert len(rows) == 16
(out / "cases.tsv").write_text("\n".join(rows) + "\n")
