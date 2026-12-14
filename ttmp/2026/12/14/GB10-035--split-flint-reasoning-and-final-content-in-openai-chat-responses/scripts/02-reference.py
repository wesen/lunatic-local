#!/usr/bin/env python3
"""Convert old raw outputs to expectations for the exact new channel digest."""
from pathlib import Path
import hashlib
import json

here = Path(__file__).resolve().parent
archive = Path("ttmp/2026/12/13/GB10-017--flint-v1-1-nvfp4-inference-on-dgx-spark/scripts")
expected = {}
for f,keys in [("03-local.txt",["arithmetic","key","reverse"]), ("02-local.txt",["long","json"])]:
    raw = (archive/f).read_bytes()
    print("FILE",f,hashlib.sha256(raw).hexdigest())
    for line in raw.splitlines():
        if not line.startswith(b"REPLY "):
            continue
        row = json.loads(line[6:])
        k = row["name"]
        if k not in keys:
            continue
        text = row["text"]
        assert text.startswith("<think>") and row["reasoning_chars"]==0
        r, marker, a = text[len("<think>"):].partition("</think>")
        assert bool(marker) == (row["finish"]=="stop")
        matches = [k]
        if k=="arithmetic":
            assert "408" in r and a=="408"
            matches.append("answer_stop")
        for name in matches:
            out = a if name==k else ""
            expectation = dict(usage={x:row["usage"][x] for x in ("completion_tokens","prompt_tokens")},
                               finish=row["finish"], limit=row["limit"], text=out, reasoning_chars=len(r),
                               digest=hashlib.sha256((r+"\0"+out).encode()).hexdigest(),
                               history_sha256=row["history_sha256"])
            print("REFERENCE",name,expectation)
            assert name not in expected
            expected[name] = expectation
assert set(expected)==set("arithmetic key reverse long json answer_stop".split())
assert json.loads(expected["json"]["text"])=={"zone":"eu","count":37}
(here/"02-expected.json").write_text(json.dumps(expected,indent=2)+"\n")
