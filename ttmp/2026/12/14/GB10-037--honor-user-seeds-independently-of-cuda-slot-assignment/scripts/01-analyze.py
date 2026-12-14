#!/usr/bin/env python3
"""Check requested vs admitted seeds independently of text. Report response differences explicitly."""
from collections import Counter
from hashlib import sha256
from pathlib import Path
import json
import sys


def summarize(file):
    print("SHA",sha256(file.read_bytes()).hexdigest())
    groups={}
    for line in file.read_text().splitlines():
        if line.startswith("ARM "):
            _,arm,family=line.split()
            assert (arm,family) not in groups
            groups[arm,family]=waves={}
        if line.startswith("WAVE "):
            _,i,*seeds=line.split()
            waves[int(i)]=wave={"wanted":list(map(int,seeds)),"rows":[],"seen":[]}
        if line.startswith("REPLY "):
            wave["rows"].append(json.loads(line[6:]))
        if line.startswith("ADMIT "):
            wave["seen"].append(tuple(map(int,line.split()[1:])))
    assert set(groups)=={(a,f) for a in ("before","after") for f in ("q4","ink")}
    for (arm,family),waves in groups.items():
        assert len(waves)==9
        reference={}
        batches=0
        order=0
        intact=0
        matches=0
        seeds=0
        for idx, wave in waves.items():
            rows,seen,wanted=(wave[k] for k in ("rows","seen","wanted"))
            assert len(seen)==len(rows)==len(wanted)
            assert Counter(wanted)==Counter(row[4] for row in seen)
            assert all(r["rep"]==idx for r in rows)
            if len(wanted)>1:
                batches+=all(r[0]==len(wanted) for r in seen)
                order+=wanted==[r[4] for r in seen]
            intact+=sum(r[4]==r[5] for r in seen)
            seeds+=len(wanted)
            results=[]
            for r in rows:
                ref=reference.setdefault(r["name"],r)
                assert ref["request_sha256"]==r["request_sha256"]
                same=r["digest"]==ref["digest"] and r["finish"]==ref["finish"]
                matches+=same
                n=next((i for i,(x,y) in enumerate(zip(ref["text"],r["text"])) if x!=y),
                       min(len(r["text"]),len(ref["text"])))
                results.append((r["name"],same,n,r["usage"]["completion_tokens"]))
            print("OBSERVED",arm,family,idx,seen,results)
        assert seeds==14 and len(reference)==3
        assert intact==(seeds if arm=="after" else 0)
        print("ARM",arm,family,"seeds",intact,seeds,"paired",batches,5,"order",order,5,
              "repeat_matches",matches-len(reference),seeds-len(reference))
        print("DISTINCT",arm,family,reference["code-37"]["digest"]!=reference["code-18446744073709551615"]["digest"])


if __name__=="__main__":
    summarize(Path(sys.argv[1]))
