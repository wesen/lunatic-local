#!/usr/bin/env python3
"""Recheck the SSE arithmetic and the original plain control. Optional arguments are mode=path."""
import json
import re
from collections import defaultdict
from pathlib import Path
from statistics import median
import sys

here = Path(__file__).resolve().parent


def read(path):
    lines = Path(path).read_text().splitlines()
    assert any(line.startswith("CANARY ") and "408" in line for line in lines), path
    prompts, = [json.loads(line[8:]) for line in lines if line.startswith("PROMPTS ")]
    rows = [json.loads(line[4:]) for line in lines if line.startswith("ROW ")]
    assert [(r["name"], r["rep"]) for r in rows] == [("warmup", -1)] + [
        (name, i) for i in range(3) for name, _ in prompts
    ], path
    specs = [re.search(r"rounds=(\d+) drafted=(\d+) accepted=(\d+).*?v_ms=([\d.]+)", line)
             for line in lines if line.startswith("[spec] out=160 ")]
    if specs:
        assert len(specs) == len(rows)
    for i, r in enumerate(rows):
        times = r["timestamps_ns"]
        assert sorted(times) == times and len(times) == r["events"]
        assert r["count"] == r["usage"]["completion_tokens"] == 160
        assert r["finish"] == "length"
        assert times[-1] - times[0] == r["elapsed_ns"]
        assert times[0] * 1e-6 == r["ttft_ms"]
        assert r["decode_tps"] == (r["count"] - 1) * 1e9 / (times[-1] - times[0])
        if specs:
            data = specs[i].groups()
            r.update(zip(("rounds", "drafted", "accepted", "verify_ms"), map(float, data)))
    return prompts, rows[1:]


def stats(rows):
    tps = [r["decode_tps"] for r in rows]
    s = dict(n=len(rows), median=median(tps), low=min(tps), high=max(tps),
             first_ms=median(r["ttft_ms"] for r in rows),
             cached=sum(r["usage"]["prompt_tokens_details"]["cached_tokens"] for r in rows),
             equal=sum(r["equal"] for r in rows))
    if "rounds" in rows[0]:
        for key in ("rounds", "drafted", "accepted", "verify_ms"):
            s[key] = sum(r[key] for r in rows)
        s["tokens_per_round"] = sum(r["count"] - 1 for r in rows) / s["rounds"]
        s["ms_per_round"] = s["verify_ms"] / s["rounds"]
    return s


def states():
    def extract(name):
        lines = [s.removeprefix("test verify_consumed_prefix_and_continue ... ")
                 for s in (here / name).read_text().splitlines()]
        return ([s for s in lines if re.match(r"len=\d+ plain=", s)],
                [s for s in lines if re.match(r"len=\d+ corruption=", s)])

    a, before = extract("11-global-only.txt")
    b, after = extract("12-per-row.txt")
    assert len(a) == len(b) == 6 and a == b
    assert len(before) == len(after) == 24
    assert sum("pass=true" in s for s in before) == 15
    assert all("pass=true" in s for s in after)
    print("6 unchanged plain vectors including continuations, 15/24 before and 24/24 after")


def main(args):
    if not args:
        states()
        args = ["global=18-global-http.txt", "plain=20-01-plain.txt", "dspark=20-02-dspark.txt",
                "dspark=20-03-dspark.txt", "plain=20-04-plain.txt"]
    prompts, plain = read(here / "14-plain-control.txt")
    expected = {r["name"]: r["digest"] for r in plain}
    assert all(r["digest"] == expected[r["name"]] for r in plain)
    print("PLAIN", json.dumps(expected))
    groups = defaultdict(list)
    for arg in args:
        mode, path = arg.split("=", 1)
        p, rows = read(here / path)
        assert p == prompts
        for r in rows:
            r["equal"] = r["digest"] == expected[r["name"]]
            if not r["equal"]:
                print("DIFFERENT", path, r["name"], r["rep"], r["digest"])
        groups[mode].extend(rows)
        print("LAUNCH", path, json.dumps(stats(rows)))
    for mode, rows in groups.items():
        for name in ["pooled"] + [p[0] for p in prompts]:
            subset = [r for r in rows if name == "pooled" or name == r["name"]]
            print("ALL", mode, name, json.dumps(stats(subset)))
    for mode, rows in groups.items():
        if mode != "global":
            assert all(r["equal"] for r in rows), mode


if __name__ == "__main__":
    main(sys.argv[1:])
