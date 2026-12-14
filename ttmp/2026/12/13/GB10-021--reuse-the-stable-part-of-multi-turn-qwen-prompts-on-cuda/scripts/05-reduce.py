#!/usr/bin/env python3
"""Within each workload, verify identical messages and exact completions across the two binaries."""
from collections import defaultdict
from pathlib import Path
import json,statistics,sys
log=Path(sys.argv[1]).read_text().splitlines()
results=defaultdict(dict)
for line in log:
    if line.startswith("TRIAL "):
        _,model,trial,version=line.split()
        key=(model,trial)
    if line.startswith("REPLY "):
        r=json.loads(line[6:])
        if r["name"] in ("long","follow"):results[key][r["name"]]=r
by=defaultdict(list)
for m in ("dense","moe"):
    for q,expected in [("long","485217"),("follow","712584")]:
        rows=[results[m,t][q] for t in ("a1","b1","b2","a2")]
        assert len(set(r["history_sha256"] for r in rows))==1
        assert all(r["finish"]=="stop" and r["text"].strip()==expected for r in rows)
        assert len({r["digest"] for r in rows})==1
        expected_hits=[0,6144,6144,0] if q=="follow" else [0]*4
        assert [r["usage"]["prompt_tokens_details"]["cached_tokens"] for r in rows]==expected_hits
        assert all(r["usage"]["prompt_tokens"]==(6833 if q=="follow" else 6805) for r in rows)
        print(m,q,rows[0]["history_sha256"])
        for t,r in zip(("a1","b1","b2","a2"),rows):
            usage=r["usage"]
            hit=usage["prompt_tokens_details"]["cached_tokens"]
            print(t,usage["prompt_tokens"],hit,usage["completion_tokens"],r["first_ms"],r["wall_ms"],r["digest"])
            by[m,q,t[0]].append(r)
        for metric in ("first_ms","wall_ms"):
            a,b=[statistics.median(r[metric] for r in by[m,q,k]) for k in "ab"]
            print("MEDIAN",m,q,metric,a,b,"ratio",a/b)
