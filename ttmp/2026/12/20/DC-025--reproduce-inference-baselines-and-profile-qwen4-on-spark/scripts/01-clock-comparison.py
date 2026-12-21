"""Recompute two separate panels. Never compare their absolute rates as a speedup."""
import json
from pathlib import Path
from statistics import median, mean

root = Path(__file__).resolve().parents[5]
def rows(pattern):
    return [json.loads(x) for x in next(root.glob(pattern)).read_text().splitlines()]

historical = rows("2026/12/19/DC-011*/scripts/evaluations.jsonl")
def rate(data, clock):
    return sum(x["tokens"] for x in data) / sum(clock(x) for x in data)

for arm in ("plain", "base", "no-route", "route"):
    panel = [x for x in historical if x["arm"] == arm]
    assert all(x["prompt"] == x["cached"] for x in panel)
    print(arm, len(panel), "HTTP pooled", round(rate(panel, lambda x: x["elapsed_ns"]/1e9), 3),
          "mean of rates", round(mean(x["tokens"]*1e9/x["elapsed_ns"] for x in panel), 3))
live = rows("2026/12/20/DC-024*/scripts/graph.jsonl")
for mode in ("Program", "Scaled"):
    panel = [x for x in live if x["label"].startswith("pair-Scaled-")
             and x["mode"].split("@")[0] == mode]
    assert len(panel) == 6
    assert all(x["usage"]["cached_tokens"] == x["usage"]["prompt_tokens"] == 43 for x in panel)
    print(mode, "client median", round(median(len(x["tokens"])*1e6/x["elapsed_us"] for x in panel), 3),
          "worker pooled", round(sum(len(x["tokens"]) for x in panel)*1e6/sum(x["run_us"] for x in panel), 3))
    print("matched / candidates", sum(r[2] for x in panel for r in x["rounds"]),
          "/", sum(r[1]-1 for x in panel for r in x["rounds"]))

print("Family, stock HTTP rate, fitted HTTP rate (pooled across both orders)")
for family in dict.fromkeys(r["family"] for r in historical):
    rates = []
    for arm in ("base", "no-route"):
        pair = [r for r in historical if r["family"] == family and r["arm"] == arm]
        assert {r["phase"] for r in pair} == {"forward", "reverse"}
        rates.append(round(rate(pair, lambda x: x["elapsed_ns"]/1e9), 2))
    print(family, *rates)
