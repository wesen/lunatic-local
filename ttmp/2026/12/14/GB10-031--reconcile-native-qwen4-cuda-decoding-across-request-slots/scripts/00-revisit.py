#!/usr/bin/env python3
"""Compare actual earlier request body hashes and decoded text characters. Never infer token IDs."""
from itertools import takewhile
from pathlib import Path
import hashlib,json,sys
here=Path(__file__).resolve().parent
refs=here.parents[2]/"13"
paths=[refs/"GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10"/"scripts/05-parallel.txt",
       refs/"GB10-023--size-native-qwen4-context-correctly-on-the-shared-memory-spark"/"scripts/08-inkplain.txt"]
for p in map(Path,sys.argv[1:] or paths):
    print("FILE",p.name,hashlib.sha256(p.read_bytes()).hexdigest())
    rows={}
    for line in p.read_text().splitlines():
        if line.startswith("REPLY "):
            r=json.loads(line[6:])
            if r["name"].startswith(("serial-","parallel-")):
                assert r["name"] not in rows
                rows[r["name"]]=r
    for k in ["code","struct"]:
        a,b=rows["serial-"+k],rows["parallel-"+k]
        assert a["request_sha256"]==b["request_sha256"] and a["history_sha256"]==b["history_sha256"]
        assert a["usage"]["prompt_tokens"]==b["usage"]["prompt_tokens"]
        assert a["usage"]["completion_tokens"]==b["usage"]["completion_tokens"]==128
        i=sum(1 for pair in takewhile(lambda p:p[0]==p[1],zip(a["text"],b["text"])))
        print("CASE",a["model"],k,"request",a["request_sha256"],"equal",a["digest"]==b["digest"],
            "common_chars",i,"lengths",len(a["text"]),len(b["text"]),
            "next",repr(a["text"][i:i+40]),repr(b["text"][i:i+40]))
