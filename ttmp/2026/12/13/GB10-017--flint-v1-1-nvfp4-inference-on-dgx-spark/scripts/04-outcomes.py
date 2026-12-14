#!/usr/bin/env python3
"""Require a complete final answer, and distinguish a parsed answer from literal API output."""
import hashlib
import json
from pathlib import Path
p=Path(__file__).resolve().parent
expected={"canary":"408","arithmetic":"408","long":"485217","key":"485217","follow":"712584","reverse":"712584"}
seen={}
for name in ["02-local","02-llama-http","03-local","03-llama"]:
    data=(p/(name+".txt")).read_bytes()
    print("INPUT",name,hashlib.sha256(data).hexdigest())
    rows=[json.loads(x[6:]) for x in data.decode().splitlines() if x.startswith("REPLY ")]
    assert len(rows)==(19 if name.startswith("02") else 3)
    for r in rows:
        k=r["name"]
        if k not in expected and k!="json":continue
        answer=r["text"].strip()
        inside=answer.startswith("<think>")
        final=answer.partition("</think>")[2].strip() if inside else answer
        def correct(x):
            if r["finish"]!="stop":return False
            if k!="json":return x==expected[k]
            try: return json.loads(x)=={"count":37,"zone":"eu"}
            except ValueError:return False
        print(k,r["finish"],r["usage"]["completion_tokens"],"separate_chars",r["reasoning_chars"],
              "inline_open",inside,"inline_closed","</think>" in answer,
              "literal",correct(answer),"parsed",correct(final))
        if name.startswith("03"):
            assert correct(final)
            seen.setdefault(k,[]).append(r["history_sha256"])
assert all(len(v)==2 and v[0]==v[1] for v in seen.values())
print("COMPLETE matched histories",len(seen))
