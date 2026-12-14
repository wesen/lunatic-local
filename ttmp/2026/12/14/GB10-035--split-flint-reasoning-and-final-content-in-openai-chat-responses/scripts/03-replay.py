#!/usr/bin/env python3
"""Check the recorded HTTP results even without a GPU or access to the checkpoint."""
from pathlib import Path
import hashlib
import json
import sys

here = Path(__file__).resolve().parent
expect = json.loads((here / "02-expected.json").read_text())
path = Path(sys.argv[1]) if len(sys.argv)>1 else here/"02-live.txt"
print("SOURCE", path.name, hashlib.sha256(path.read_bytes()).hexdigest())
rows = {}
for line in path.read_text().splitlines():
    if not line.startswith("REPLY "):
        continue
    r = json.loads(line[6:])
    k = r["name"]
    key = (k, r["stream"])
    assert key not in rows
    ref = expect[k]
    for field in ("history_sha256","limit","finish","text","reasoning_chars","digest"):
        assert r[field] == ref[field], (k,field)
    for field,n in ref["usage"].items():
        assert r["usage"][field]==n, (k,field)
    assert r["usage"]["total_tokens"]==sum(ref["usage"].values())
    rows[key] = r
assert set(rows)=={(k,mode) for k in expect for mode in (True,False)}
for k in expect:
    r=rows[k,True]
    print("PAIR", k, r["usage"]["prompt_tokens"], r["usage"]["completion_tokens"],
          r["reasoning_chars"], json.dumps(r["text"]), r["finish"])
print("PASS", len(rows), "distinct responses and", len(expect), "matched pairs")
