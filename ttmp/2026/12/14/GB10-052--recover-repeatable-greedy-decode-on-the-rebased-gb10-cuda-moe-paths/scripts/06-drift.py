#!/usr/bin/env python3
"""Separate repeatability from equivalence between versions. Inspect only stored public fixture text."""
import contextlib,io,runpy,statistics
from pathlib import Path
here=Path(__file__).resolve().parent
p=runpy.run_path(str(here/'00-repeat.py'))
with contextlib.redirect_stdout(io.StringIO()):
    prior=p["parse"](p["read"](str(next(here.parents[1].glob("GB10-050--*/scripts/05-compare.txt.gz")))),"BENCH")
    runs=p["parse"](p["read"](str(here/"03-verify.txt.gz")),"TRIAL")
    flint=p["parse"](p["read"](str(here/"05-arithmetic.txt.gz")),"TRIAL")["flint"]
def check(old,new):
    assert len(old)==len(new)==11
    mismatched=[]
    for a,b in zip(old,new):
        assert all(a[k]==b[k] for k in ['name','rep','request_sha256'])
        if p["key"](a)!=p["key"](b):
            mismatched.append((a,b))
    return mismatched
for name,group in runs.items():
    baseline=prior[name][0][1]
    for arm,rows in group:
        assert not check(rows,group[0][1])
        diffs=check(baseline,rows)
        print("OLD",name,"NO_PDL",arm,"changed",len(diffs),[x["name"] for x,y in diffs])
        if name=="moe":
            assert all(x["name"]=="prose" and x["text"] and y["text"] for x,y in diffs)
            for x,y in diffs:
                i=next(n for n,(a,b) in enumerate(zip(x["text"],y["text"])) if a!=b)
                print("PROSE",x["rep"],"index",i,"old",repr(x["text"][i:]),"new",repr(y["text"][i:]))
                assert x["text"][i:].replace("AI","artificial intelligence",1).startswith(y["text"][i:])
rates=[]
for arm,rows in flint:
    diffs=check(prior["flint"][0][1],rows)
    if arm=="0":
        assert not check(runs["flint"][0][1],rows)
    else:
        assert arm=="1" and not diffs
    rates.append(statistics.median(x["tps"] for x in rows[2:]))
    print("HMMA",arm,"changed_from_old",len(diffs),"median",rates[-1])
print("HMMA_PAIRS_PCT",*[100*(rates[b]/rates[a]-1) for a,b in [(0,1),(3,2)]])
