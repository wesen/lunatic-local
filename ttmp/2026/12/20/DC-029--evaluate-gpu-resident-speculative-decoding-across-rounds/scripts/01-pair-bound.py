"""Counterfactual bound for pairing consecutive warmed verification graphs."""
import json
from collections import defaultdict
from pathlib import Path

root = Path(__file__).resolve().parents[5]
folder=next(root.glob("2026/12/19/DC-010*/scripts"))
intervals=defaultdict(list)
for line in (folder/"intervals.jsonl").read_text().splitlines():
    x=json.loads(line)
    intervals[x["generation"]].append(x)
pairs=rounds=gaps=decode=all_gaps=same_width=0
for line in (folder/"profiled.txt").read_text().splitlines():
    if not line.startswith("GAPS "):
        continue
    r=json.loads(line[5:])
    if r["phase"] not in ("forward","reverse"):
        continue
    xs=sorted(intervals[r["generation"]],key=lambda x:x["seq"])
    assert [x["seq"] for x in xs]==list(range(len(r["rounds"])))
    decode+=r["decode_ns"]
    rounds+=len(xs)
    all_gaps+=sum(x["start"]-x["ready"] for x in xs)
    # Drop only the pre-launch gap of the second graph of a pair.
    for i in range(1,len(xs),2):
        pairs+=1
        gaps+=xs[i]["start"]-xs[i]["ready"]
        same_width+=r["rounds"][i-1]["width"]==r["rounds"][i]["width"]
assert decode>all_gaps>=gaps>0
print("graphs",rounds,"pairs",pairs,"equal realized widths",same_width)
print("decode ns",decode,"all gaps ns",all_gaps,"pair gaps ns",gaps)
print("fixed work gain percent", round(100*gaps/(decode-gaps),6))
print("additional work per pair erasing gain in us",round(gaps/pairs/1000,3))
