#!/usr/bin/env python3
"""Reduce 07-stream.py transcripts. Pass a reference first, then its controls."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
from statistics import median
import sys


def median_field(rows, key):
    values = [r[key] for r in rows if r[key] is not None]
    return round(median(values), 6) if values else None


def read(path, *, long_count=3):
    raw = path.read_bytes()
    print("FILE", path.name, hashlib.sha256(raw).hexdigest())
    rows = {}
    counts = defaultdict(int)
    suite = None
    groups = defaultdict(list)
    for line in raw.decode(errors="replace").splitlines():
        if line.startswith("SUITE "):
            suite = line.split()[-1]
        if line.startswith(("PAIR ", "CANARY ", "JSON_MATCH ", "RETRIEVAL ", "REVERSE ", "RUN ")):
            print(line)
        if "REPLY {" not in line:
            continue
        row, _ = json.JSONDecoder().raw_decode(line[line.index("REPLY {") + 6:])
        name = row["name"]
        k = (suite, name, row["rep"])
        assert k not in rows and suite, k
        rows[k] = row
        u = row["usage"]
        n = u["completion_tokens"]
        events = row["event_ns"]
        assert events == sorted(events)
        if row["tps"] is not None:
            assert row["tps"] == (n-1)*1e9/(events[-1]-events[0])
        cache = (u.get("prompt_tokens_details") or {}).get("cached_tokens")
        row["cache"] = cache
        if suite == "single" and name in ("code", "struct", "prose"):
            groups[name].append(row)
            groups["pooled"].append(row)
        else:
            print("CASE", suite, name, row["rep"], u["prompt_tokens"], n, cache,
                  row["finish"], round(row["first_ms"] or 0, 3) if events else None,
                  round(row["wall_ms"], 3), row["reasoning_chars"], repr(row["text"][:100]))
        counts[suite] += 1
    for name, group in sorted(groups.items()):
        print("RATES", name, len(group),
              "tps/whole/first_ms", *(median_field(group, k) for k in ("tps","wall_tps","first_ms")),
              "prompt", sorted({r["usage"]["prompt_tokens"] for r in group}),
              "completion", sorted({r["usage"]["completion_tokens"] for r in group}),
              "digests", len({r["digest"] for r in group}), "reasoning_chars", sum(r["reasoning_chars"] for r in group),
              "finish", sorted({r["finish"] for r in group}), "cached", sorted({str(r["cache"]) for r in group}))
    for suite, expected in {"single":11,"features":5,"long":long_count,"parallel":5}.items():
        if suite in counts:
            print("COUNT", suite, counts[suite], "/", expected)
            assert counts[suite] == expected
    if "features" in counts:
        print("SEED_MATCH", rows["features","seed",0]["digest"] == rows["features","seed",1]["digest"])
        print("STOP_HIDDEN", "5" not in rows["features","stop",0]["text"])
    if "parallel" in counts:
        for name in ("code","struct"):
            print("PAIR_MATCH", name,
                  rows["parallel","serial-"+name,0]["digest"] == rows["parallel","parallel-"+name,0]["digest"])
    assert rows, "no completed suite"
    return rows


def compare(a, b):
    for suite in sorted({s for s, _, _ in a.keys() | b.keys()}):
        keys = sorted(k for k in a.keys() & b.keys() if k[0] == suite)
        if not keys:
            continue
        mismatches = [k[1:] for k in keys if a[k]["digest"] != b[k]["digest"]]
        print("COMPARE", suite, "common", len(keys), "history", sum(a[k]["history_sha256"] == b[k]["history_sha256"] for k in keys),
              "prompt_lengths", sum(a[k]["usage"]["prompt_tokens"] == b[k]["usage"]["prompt_tokens"] for k in keys),
              "digest", len(keys)-len(mismatches), "finish", sum(a[k]["finish"] == b[k]["finish"] for k in keys),
              "completion_counts", sum(a[k]["usage"]["completion_tokens"] == b[k]["usage"]["completion_tokens"] for k in keys),
              "different", mismatches)


if __name__ == "__main__":
    reference = read(Path(sys.argv[1]))
    for filename in sys.argv[2:]:
        compare(reference, read(Path(filename)))
