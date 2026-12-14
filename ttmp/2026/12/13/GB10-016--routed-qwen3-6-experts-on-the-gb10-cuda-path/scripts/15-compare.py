#!/usr/bin/env python3
"""ABBA medians, paired by request body and repetition, including cold worker telemetry."""
from pathlib import Path
import json
from statistics import median, mean
import sys

data = Path(sys.argv[1]).read_text()
replies = {}
def extract(k):
    return data.split("BEGIN "+k+"\n",1)[1].split("\nEND "+k,1)[0].splitlines()
def rates(r):
    assert r["finish"]=="length" and r["usage"]["completion_tokens"]==128
    t = r["event_ns"]
    return (127e9/(t[-1]-t[0]),128000/r["wall_ms"],r["first_ms"])
def med(rs):
    return [round(median(v),6) for v in zip(*(rates(r) for r in rs))]
for run in ("a1","b1","b2","a2"):
    lines = extract(run+".http")
    rows = [json.JSONDecoder().raw_decode(line.split("REPLY ",1)[1])[0] for line in lines if "REPLY {" in line]
    stats = extract(run+".stat")
    gpu = [[float(x) for x in line.split(",")[1:]] for line in stats if line.startswith("GPU ") and len(line.split(","))==6]
    cpu = [list(map(int, line.split()[3:11])) for line in stats if line.startswith("STAT ")]
    diff = [b-a for a,b in zip(cpu[0],cpu[-1])]
    alloc = [line[6:].strip() for line in stats if line.startswith("ALLOC ") and line[6:].strip()]
    assert len(rows)==11
    replies[run] = {(r["name"],r["rep"]):r for r in rows[2:]}
    print("TRIAL",run,"decode/whole/first_ms",med(rows[2:]),"canary",repr(rows[0]["text"]),"cpu_busy_pct", round(100*(1-sum(diff[3:5])/sum(diff)),3))
    print("GPU range min/median/max temp,sm,power,busy,mem",[(min(q),median(q),max(q)) for q in zip(*gpu)],"starting MiB",alloc[0])
for key in replies['a1']:
    assert len({v[key]["history_sha256"] for v in replies.values()})==1
for group in ("a","b"):
    p,q = [replies[group+i] for i in ("1","2")]
    print("GROUP",group,"digest repeats",sum(p[k]["digest"]==q[k]["digest"] for k in p))
    for name in ["all","code","struct","prose"]:
        block = [r for r in [*p.values(),*q.values()] if name=="all" or r["name"]==name]
        print("GROUP",group,name,len(block),med(block),"aggregate wall",sum(r["usage"]["completion_tokens"] for r in block)*1000/sum(r["wall_ms"] for r in block))
delta = [rates(replies["a"+i][k])[0]/rates(replies["b"+i][k])[0] for k in replies["a1"] for i in ("1","2")]
print("RATIOS",delta,"wins",sum(r>1 for r in delta),"median",median(delta),"mean",mean(delta))
