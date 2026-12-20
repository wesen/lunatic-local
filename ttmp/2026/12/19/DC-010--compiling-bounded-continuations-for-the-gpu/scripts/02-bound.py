"""Warm, fixed-ID E4 feasibility test. Run in this directory after 00-run.sh."""
import json
from collections import Counter, defaultdict
from math import ceil
from pathlib import Path

def requests(filename):
    return [json.loads(line[5:]) for line in Path(filename).read_text().splitlines() if line.startswith("GAPS ")]

def signature(r):
    return (r["tokens"], [(x["position"], x["requested"], x["width"], x["matched"], x["delivered"])
                          for x in r["rounds"]])

def pct(values):
    return sorted(values)[ceil(.95*len(values))-1]

def warm(row):
    return row["phase"] in ("forward","reverse")

def ns(row):
    return row["decode_ns"]

def event_cost(r):
    return sum(x["before_gpu_us"]*1000 for x in r["timing"])

def bound(label, numerator, denominator):
    frac = numerator / denominator
    print(label,"charged_ns",round(numerator),"decode_ns",denominator,
          "fraction_pct",round(100*frac,4),"gain_ceiling_pct",round(100*frac/(1-frac),4))
    return frac

graph = requests("graphs.txt")
direct = requests("direct.txt")
profile = requests("profiled.txt")
trace = defaultdict(list)
for line in Path("intervals.jsonl").read_text().splitlines():
    r = json.loads(line)
    group = trace[r["generation"]]
    assert r["seq"] == len(group)
    assert 0 <= r["busy"] <= r["start"]-r["ready"] and r["end"]>=r["start"]
    group.append(r)

assert len(graph)==len(direct)==len(profile)==len(trace)
seen={}
for a,b,c in zip(graph,direct,profile):
    assert signature(a)==signature(b)==signature(c)
    assert a["case"]==b["case"]==c["case"] and a["phase"]==b["phase"]==c["phase"]
    assert len(trace[c["generation"]])==len(c["rounds"])
    if warm(a):
        assert signature(a)==seen.setdefault(a["case"],signature(a))
        assert all(x["graph"] for x in a["rounds"]) and all(not x["graph"] for x in b["rounds"])
        if a["timing"]:
            assert all(m["dispatch"]=="replay" for m in a["timing"])
            assert all(m["dispatch"]=="direct" for m in b["timing"])
    if a["phase"]=="cancel":
        first,=a["rounds"]
        assert len(a["tokens"])==2 and first["delivered"]==1
        assert a["tokens"]==seen[a["case"]][0][:2]
        print(a["case"],"cancel undelivered",first["produced"]-first["delivered"],
              "return_ns",a["ns"]-a["at_ns"][-1])

for name in seen:
    cold = next(r for r in graph if r["case"]==name and r["phase"]=="cold")
    print(name, "cold matches warmed IDs", cold["tokens"]==seen[name][0],
          "cold matches warmed plan",signature(cold)==seen[name])
for name, data in [("graph",graph),("direct",direct),("profile",profile)]:
    for marked in [False,True]:
        rows=[r for r in data if warm(r) and bool(r["timing"])==marked]
        gaps=[y-x for r in rows for x,y in zip(r["at_ns"],r["at_ns"][1:])]
        print(name,"markers",marked,"decode_ms",round(sum(map(ns,rows))/1e6,3),
              "rate",round(1e9*sum(len(r["tokens"])-1 for r in rows)/sum(map(ns,rows)),3),
              "callback_p95_ms",round(pct(gaps)/1e6,4))
    print("dispatches with markers incl setup",dict(Counter(x["dispatch"] for r in data for x in r["timing"] or [])))

timed=[r for r in graph if warm(r) and r["timing"]]
plain=[r for r in graph if warm(r) and not r["timing"]]
ratios=[bound("event",sum(map(event_cost,timed)),sum(map(ns,timed)))]
print("marker time change pct",round(100*(sum(map(ns,timed))/sum(map(ns,plain))-1),4))
measured=[r for r in profile if warm(r)]
intervals=[d for r in measured for d in trace[r["generation"]]]
print("CUPTI graph intervals",len(intervals),"busy auxiliary ns",sum(d["busy"] for d in intervals),
      "uncovered ns",sum(d["uncovered"] for d in intervals),
      "before host submission ns",sum(max(0,d["submit"]-d["ready"]) for d in intervals))
def charge(r):
    return sum(x["start"]-x["ready"] for x in trace[r["generation"]])
ratios.append(bound("profiler",sum(map(charge,measured)),sum(map(ns,measured))))
# Conservative sensitivity analysis. Pair the largest observed charged
# interval sum with the smallest unmarked denominator for each prompt.
for case in seen:
    highest=max([event_cost(r) for r in timed if r["case"]==case]+[charge(r) for r in measured if r["case"]==case])
    lowest=min(ns(r) for r in plain if r["case"]==case)
    ratios.append(bound(case,highest,lowest))
print("E4", "stop" if max(ratios)<3/103 else "investigate", "required removable fraction",3/103)
