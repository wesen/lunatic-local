#!/usr/bin/env python3
"""Validate timing and identities against the original native-template plain release.
Supply one or more files. Relative names resolve in the ticket scripts directory.
"""
import json
import re
import statistics as stats
import sys
from collections import Counter, defaultdict
from pathlib import Path

here = Path(__file__).resolve().parent


def read(filename):
    lines = (here / filename).read_text().splitlines()
    rows = [json.loads(s[3:]) for s in lines if s.startswith("C1 ")]
    assert len(rows) == 42 and rows[0]["digest"] == rows[1]["digest"]
    prompts = {a[0]: a[3] for line in (here / "00-source.txt").read_text().splitlines()[4:] if (a := line.split())}
    assert list(prompts) == [r["id"] for r in rows[2:]]
    specs = [re.search(r"out=(\d+) rounds=(\d+) drafted=(\d+) accepted=(\d+).*?v_ms=([\d.]+)", s)
             for s in lines if s.startswith("[spec] ")]
    if specs:
        assert len(specs) == len(rows)
    for i, r in enumerate(rows):
        n = r["usage"]["completion_tokens"]
        t = r["times_ns"]
        assert t == sorted(t) and t[-1] <= r["end_ns"]
        assert r["tps"] == (n-1)*1e9/(r["end_ns"]-t[0])
        assert r["published_rounding"] == round(r["tps"], 1)
        if i >= 2:
            assert r["prompt_sha"] == prompts[r["id"]]
        if specs:
            out, rounds, drafts, accepted, verify = specs[i].groups()
            r.update(rounds=int(rounds), drafts=int(drafts), accepted=int(accepted),
                     verify=float(verify), generated=int(out))
    return rows[2:]


def summary(rows):
    times = [r["published_rounding"] for r in rows]
    counts = [r["usage"]["completion_tokens"] for r in rows]
    s = dict(median_tps=stats.median(times), low=min(times), high=max(times),
             med_tokens=stats.median(counts), total_tokens=sum(counts),
             first_ms=stats.median(r["times_ns"][0]*1e-6 for r in rows),
             med_prompt=stats.median(r["usage"]["prompt_tokens"] for r in rows),
             cached=sum(r["usage"]["prompt_tokens_details"]["cached_tokens"] for r in rows),
             reasoning_chars=sum(r["reasoning_chars"] for r in rows),
             finish=dict(Counter(r["finish"] for r in rows)))
    if "rounds" in rows[0]:
        for k in ("rounds", "drafts", "accepted", "verify", "generated"):
            s[k] = sum(r[k] for r in rows)
        s["ms_per_round"] = s["verify"]/s["rounds"]
        s["visible_progress"] = (sum(counts)-len(counts))/s["rounds"]
    return s


def main(files):
    plain = read("02-plain.txt")
    mismatches = []
    for f in files:
        rows = read(f)
        groups = defaultdict(list)
        mismatched = []
        for p, r in zip(plain, rows):
            if (r["digest"], r["usage"], r["finish"]) != (p["digest"], p["usage"], p["finish"]):
                mismatched.append(r["id"])
            groups[r["category"]].append(r)
        med = []
        for k, group in groups.items():
            assert len(group) == 5
            s = summary(group)
            med.append(s["median_tps"])
            print("CATEGORY", f, k, json.dumps(s))
        print("OVERALL", f, "mean_of_medians", stats.mean(med), "different", mismatched,
              "all_rows", json.dumps(summary(rows)))
        mismatches.extend(mismatched)
    assert not mismatches, mismatches


if __name__ == "__main__":
    main(sys.argv[1:] or ["02-plain.txt", "02-dspark.txt"])
