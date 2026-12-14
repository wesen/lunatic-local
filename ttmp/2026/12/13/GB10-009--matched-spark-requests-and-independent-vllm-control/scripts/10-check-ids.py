#!/usr/bin/env python3
"""Check fresh prompt IDs and lengths versus all four previously timed configuration logs."""
import hashlib,json
from pathlib import Path
root=Path(__file__).resolve().parent
data={"RUST_IDS":{},"VLLM_IDS":{}}
for row in (root/"09-tokens.txt").read_text().splitlines():
    if row.startswith(("VLLM_IDS ","RUST_IDS ")):
        mode,key,ids=row.split(" ",2)
        assert key not in data[mode]
        data[mode][key]=json.loads(ids)
a,b=data.values()
assert len(a)==len(b)==40
for key,ids in a.items():
    eq=(ids==b[key])
    print(key,len(ids),len(b[key]),eq,hashlib.sha256(json.dumps(ids).encode()).hexdigest())
print("exact",sum(ids==b[key] for key,ids in a.items()),"of",len(a),"tokens",sum(map(len,a.values())))
for log in ("03-vllm","05-matched","05-plain","05-compact"):
    rows=[json.loads(row[3:]) for row in (root/(log+".txt")).read_text().splitlines() if row.startswith("C1 ")]
    rows=[r for r in rows if r["category"]!="warmup"]
    assert len(rows)==40 and set(a)==set(r["id"] for r in rows)
    source=b if log=="03-vllm" else a
    print(log,"timed_length_matches",sum(len(source[r["id"]])==r["usage"]["prompt_tokens"] for r in rows))
    assert all(len(source[r["id"]])==r["usage"]["prompt_tokens"] for r in rows)
assert a==b
