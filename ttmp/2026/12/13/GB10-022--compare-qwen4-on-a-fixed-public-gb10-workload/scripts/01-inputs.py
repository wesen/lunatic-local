#!/usr/bin/env python3
"""Regenerate the original inputs from immutable Git objects. No upstream code is executed."""
import ast
import hashlib
import json
import random
import subprocess
import sys
from pathlib import Path

REV = "c64a4600f9603ab41c2455845907d754b33c495b"
HERE = Path(__file__).resolve().parent
SOURCE = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("../ninfer")


def read(name):
    data = subprocess.check_output(["git", "-C", SOURCE, "show", REV + ":" + name])
    print("SHA", hashlib.sha256(data).hexdigest(), len(data), name)
    return data


def constants(script, keys):
    tree = ast.parse(read("tools/bench/" + script))
    return {n.targets[0].id: ast.literal_eval(n.value)
            for n in tree.body if isinstance(n, ast.Assign) and
            getattr(n.targets[0], "id", "") in keys}


print("SOURCE", REV, sys.version)
corpus = constants("run_serve_corpus.py",
                   {"SCENARIO_FIXTURES", "LONG_DECODE_FIXTURES", "SEEDS", "WARMUP_FIXTURE"})
schedule = constants("run_serve_concurrency.py",
                     {"CORPUS_ORDER_SEED", "SATURATION_SEEDS", "SATURATION_FIXTURE"})
meta = {case["name"]: case for case in json.loads(read("examples/cli/manifest.json"))["cases"]}
for path in ("LICENSE", "docs/performance/qwen4-35b-a3b.md", "docs/performance/methodology.md"):
    read(path)
names = {name: "aime" for name in corpus["LONG_DECODE_FIXTURES"]}
names.update({name: group for group, cases in corpus["SCENARIO_FIXTURES"].items() for name in cases})
fixtures = {}
for name, group in [*names.items(), (corpus["WARMUP_FIXTURE"], "warmup")]:
    info = meta[name]
    data = read("examples/cli/" + info["messages"])
    expected = info.get("messages_sha256")
    if name == schedule["SATURATION_FIXTURE"]:
        # The manifest still lists the pre-b2514a7 fixture. The runner reads the file.
        print("STALE", name, expected)
        expected = "2cf0c34853c8fe66851c2aabf57e8e3fa8e8c197b0c6c8305dac589e09900d2b"
    if group == "warmup":
        expected = "c5d5a16e3dd26a47c67a5da30b803739404611dafe1e753a9ccb982befb3ac7a"
    assert hashlib.sha256(data).hexdigest() == expected
    rows = json.loads(data)
    assert [t["role"] for t in rows] in (["user"], ["system", "user"])
    fixtures[name] = dict(messages=rows, category=group, thinking=info["thinking"],
                          max_tokens=info["max_new"], oracle=info.get("oracle"))
cases = [(name, seed) for name in names for seed in corpus["SEEDS"]]
order = list(range(len(cases)))
random.Random(schedule["CORPUS_ORDER_SEED"]).shuffle(order)
assert len(set(cases)) == len(set(order)) == 75
jobs = [[i, *cases[i]] for i in order]
file = HERE / "inputs.json"
with file.open("w", encoding="utf-8") as f:
    json.dump(dict(rev=REV, fixtures=fixtures, jobs=jobs, warmup=corpus["WARMUP_FIXTURE"],
                   saturation=schedule["SATURATION_FIXTURE"], seed=schedule["SATURATION_SEEDS"][0]),
              f, ensure_ascii=False, separators=(",", ":"))
print("BUNDLE", hashlib.sha256(file.read_bytes()).hexdigest(), file.stat().st_size)
for j, (i, name, seed) in enumerate(jobs):
    print("JOB", j, i, name, seed, fixtures[name]["max_tokens"], fixtures[name]["thinking"])
