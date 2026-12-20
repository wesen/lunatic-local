"""Recheck the non-HTTP controls from the files beside this script."""
from collections import defaultdict
from math import ceil
from pathlib import Path
from statistics import median
import json


def read(name):
    return [json.loads(line) for line in Path(__file__).with_name(name).read_text().splitlines()]


dense = read("dense.jsonl")
schedule = json.loads(Path(__file__).with_name("schedule.json").read_text())
expected = {f["test"] for f in schedule["families"]}
pairs = {}
for row in dense:
    key = row["id"], row["phase"], row["width"]
    assert key not in pairs
    pairs[key] = row
    assert row["equal"] == (row["serial"][1:1+row["width"]] == row["actual"])
assert set(pairs) == {(i, p, w) for i in expected for p in ("warm","capture","forward","reverse") for w in (2,4)}
print("Dense serial disagreements over all passes", [k for k,r in pairs.items() if not r["equal"]])
diffs = []
for i in sorted(expected):
    for phase in ("forward","reverse"):
        a, b = (pairs[i,phase,w] for w in (2,4))
        assert (a["position"], a["serial"]) == (b["position"], b["serial"])
        diffs.append((b["ns"] - a["ns"])/1e6)
for w in (2,4):
    ms = [r["ns"]/1e6 for (i,p,width),r in pairs.items() if width == w and p in ("forward","reverse")]
    print("dense width", w, "median ms", round(median(ms),4))
print("dense paired ms difference median", round(median(diffs),4), "positive",sum(d > 0 for d in diffs),"of",len(diffs))

records = read("raw-greedy.jsonl")
table = {(r["name"],r["arm"],r["warm"],r["reverse"]):r for r in records}
arms = ["plain","native","compiled","four","eight","twelve","sixteen","confidence","distinct","groups"]
assert len(table) == len(records)
assert set(table) == {(name,arm,warm,rev) for name in ("prose","code","records") for arm in arms
                      for warm,rev in ((True,False),(False,False),(False,True))}
by_arm = defaultdict(list)
for (name, arm, warm, rev), r in table.items():
    assert r["equal"] and not r["sampled"]
    assert r["tokens"] == table[name,"plain",False,rev]["tokens"]
    assert r["decode_ns"] == r["ns"] - r["at_ns"][0]
    assert r["decode_tokens"] == r["delivered"]-1
    if not warm:
        if arm == "compiled":
            assert r["widths"] == table[name,"native",warm,rev]["widths"]
        by_arm[arm].append(r)
print("Q4 post-first-callback tokens/s, callback p95 ms, control ns per launch")
for arm in arms:
    runs = by_arm[arm]
    gaps = sorted(b-a for r in runs for a,b in zip(r["at_ns"][:r["delivered"]], r["at_ns"][1:r["delivered"]]))
    launches = sum(len(r["widths"]) for r in runs)
    print(arm, round(1e9*sum(r["decode_tokens"] for r in runs)/sum(r["decode_ns"] for r in runs),2),
          round(gaps[ceil(.95*len(gaps))-1]/1e6,3),
          round(sum(r["control_ns"] for r in runs)/launches,1) if launches else "-")
