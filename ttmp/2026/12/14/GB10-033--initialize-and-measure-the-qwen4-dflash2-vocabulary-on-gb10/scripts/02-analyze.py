#!/usr/bin/env python3
"""Reduce the draft vocabulary screen. Count coverage independently of measured acceptance."""
from collections import Counter
import gzip
import json
from pathlib import Path
import sys

ORDER = ["base", "fill", "feedback", "large", "combined", "full", "fill--no-draft", "repeat"]
PLAIN = "fill--no-draft"
NO_STOP = 2**32-1

def add_case(cases, line):
    f = line.split()
    if not f:
        return
    if f[0] == "BEGINROW":
        _, kind, name, seed, limit, count, greedy = f
        assert greedy == "false" and all(p["name"] != name for p in cases)
        cases.append(dict(kind=kind,name=name,seed=int(seed),limit=int(limit),count=int(count)))
    elif f[0] == "METRIC":
        row = cases[-1]
        assert f[1:3] == [row["kind"], row["name"]] and int(f[3]) == row["count"]
        assert len(f)==12 and "n" not in row
        row.update(n=int(f[4]),prefill=float(f[5]),verify=float(f[6]),rounds=int(f[7]),
                   acc=int(f[8]),draft=int(f[9]),wall=float(f[10]),stop=int(f[11]))
    elif f[0] in ("OUTPUT", "PROMPT"):
        tag, name, payload = line.split(" ", 2)
        row = cases[-1]
        assert name==row["name"] and tag.lower() not in row
        row[tag.lower()] = json.loads(payload)
        if tag=="OUTPUT":
            assert len(row["prompt"])==row["count"] and len(row["output"])==row["n"]
            assert row["wall"] > 0 and row["acc"] <= row["draft"]
            assert row["n"] == row["limit"] or row["stop"] < NO_STOP

def read(path):
    lines = gzip.open(path, "rt") if path.suffix == ".gz" else path.open()
    runs = {}
    priors = {}
    arm = None
    with lines:
        for line in lines:
            if line.startswith("ARM "):
                assert arm is None
                arm = line.split()[1]
                if arm == "fill" and "fill" in runs:
                    arm = "repeat"
                assert arm not in runs
                runs[arm] = []
            elif line.startswith("CHECKED "):
                assert arm and arm not in priors
                static, checked, total, h, vocab, codes, scales = map(int,line.split()[1:])
                assert h==2048 and vocab==248320 and codes==checked*h and scales==checked*4
                assert total==static+4096 and (checked==static if arm=="base" else checked==total)
                assert total==(61440 if arm in ("large","combined") else 40960)
            elif line.startswith("PRIOR "):
                ids = json.loads(line.split(" ",1)[1])
                assert len(ids)==len(set(ids))==checked and 0<=min(ids)<=max(ids)<vocab
                assert ids[:static]==sorted(ids[:static]) and arm not in priors
                priors[arm]=(static,ids)
            elif line.startswith("ENDARM"):
                assert arm and len(runs[arm])==16
                arm = None
            elif arm:
                add_case(runs[arm],line)
    assert arm is None and list(runs)==ORDER
    assert priors["fill"]==priors["feedback"]==priors["repeat"]
    assert priors["large"]==priors["combined"]
    assert priors["base"][1]==priors["fill"][1][:priors["fill"][0]]
    return runs, priors

def compare(row, ref):
    for k in ("kind","name","seed","count","limit","prompt"):
        assert row[k]==ref[k],(k,row["name"])
    x,y=row["output"],ref["output"]
    return next((i for i,(a,b) in enumerate(zip(x+[row["stop"]],y+[ref["stop"]],strict=False))
                 if a!=b), -1 if len(x)==len(y) else min(len(x),len(y)))

def summarize(rows):
    n=sum(r["n"] for r in rows)
    seconds=sum(r["wall"] for r in rows)
    verify=sum(r["verify"] for r in rows)
    rounds=sum(r["rounds"] for r in rows)
    accepted=sum(r["acc"] for r in rows)
    drafted=sum(r["draft"] for r in rows)
    return (f"n {n} wall_s {seconds:.6f} wall_tps {n/seconds:.4f} verify_s {verify:.6f} "
            f"rounds {rounds} accepted {accepted} drafted {drafted} "
            f"round_ms {verify*1e3/rounds if rounds else 0:.5f} "
            f"produced_per_round {1+accepted/rounds if rounds else 0:.5f} "
            f"accepted_pct {100*accepted/drafted if drafted else 0:.4f}")

def coverage(arm,prior,refs):
    # Replay note_tokens_async in order, including the cross-request ring.
    # Ignore uninitialized positions in the old projection. Count the first
    # token separately by leaving it out of proposed positions.
    fixed, initial = prior
    permanent = set(initial[:fixed])
    ring = initial[fixed:] or [None]*4096
    available = set(initial)
    cur = 0
    all_counts=Counter()
    for row in refs:
        added=0
        for t in row["prompt"]:
            if t in available:
                continue
            if ring[cur] is not None:
                available.remove(ring[cur])
            ring[cur]=t
            available.add(t)
            cur=(cur+1)%len(ring)
            added+=1
            if added==len(ring):
                break
        if row["kind"]=="warmup":
            continue
        misses = Counter(t for t in row["output"][1:] if t not in available)
        unique_misses = set(misses)-set(row["output"][:1])
        counts = Counter(n=len(row["output"])-1, fixed_miss=sum(t not in permanent for t in row["output"][1:]),
                         prompt_added=added, miss=sum(misses.values()),
                         repeat_bound=sum(misses.values())-len(unique_misses))
        print("COVER",arm,row["name"],*counts.values())
        all_counts.update(counts)
    print("COVER_ALL",arm,dict(all_counts),"miss_pct",round(100*all_counts["miss"]/all_counts["n"],5))

def main(path):
    runs,priors=read(path)
    refs=runs[PLAIN]
    assert refs[0]["kind"]=="warmup" and refs[0]["limit"]==8
    assert all(r["limit"]==512 for r in refs[1:])
    assert all(r["rounds"]==0 for r in refs)
    for arm,rows in runs.items():
        for row,ref in zip(rows,refs,strict=True):
            where=compare(row,ref)
            row["eq"]=where==-1
            if row["kind"]=="warmup":
                continue
            print("ROW",arm,row["name"],"first_diff",where,summarize([row]))
        print("ARM",arm,"exact",sum(r["eq"] for r in rows[1:]),summarize(rows[1:]))
        for kind in sorted({r["kind"] for r in rows[1:]}):
            group=[r for r in rows[1:] if r["kind"]==kind]
            print("GROUP",arm,kind,"exact",sum(r["eq"] for r in group),len(group),summarize(group))
    print("COVER fields arm case n fixed_miss prompt_added miss repeat_bound")
    for arm in ("base","fill","large"):
        coverage(arm,priors[arm],refs)

if __name__=="__main__":
    main(Path(sys.argv[1]))
