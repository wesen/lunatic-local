#!/usr/bin/env python3
"""Bind identical IDs to the three archived external and native greedy transcripts."""
from pathlib import Path
import json
import hashlib
import sys

here=Path(__file__).resolve().parent
old=here.parents[2]/"13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts"
def lines(filename,tag):
    p=old/filename
    print("SOURCE",p.name,hashlib.sha256(p.read_bytes()).hexdigest())
    return {s.split()[1]:json.loads(s.split(" ",2)[2]) for s in p.read_text().splitlines() if s.startswith(tag+" ")}
def show(p,n,s):
    b=s.encode()
    print("OUTPUT",p,n,len(b),hashlib.sha256(b).hexdigest())
    (here/p).write_bytes(b)

data=lines("03-ids.txt","IDS")
truth=lines("07-force.txt","TRUTH")
pred=lines("07-force.txt","PREDICTIONS")
assert set(data)=={"code","math","prose"}
records=[]
fixture={}
for name,d in data.items():
    ids=d["prompt"]
    observed=d["generated"]
    assert len(ids)==d["usage"]["prompt_tokens"]
    assert len(observed)==d["usage"]["completion_tokens"]==160
    assert observed==truth[name+"-forced"]
    native=truth[name+"-local"]
    assert native==pred[name+"-local"]
    prior=pred[name+"-forced"]
    wrong=[j for j,(a,b) in enumerate(zip(observed,prior,strict=True)) if a!=b]
    assert native[:wrong[0]+1]==prior[:wrong[0]+1] and wrong[0]>0
    print(name,len(ids),len(observed)-len(wrong),wrong[0],observed[wrong[0]],native[wrong[0]],wrong)
    fixture[name]=dict(prompt=ids,external=observed,native=native,prior=prior,wrong=wrong)
    records.append(f'("{name}",&{ids},&{observed},&{native},&{prior})')
assert sum(len(v["wrong"]) for v in fixture.values())==47
print("PASS 433/480 on archived external histories including three shared first tokens")
show("00-fixed.json",len(data),json.dumps(fixture,sort_keys=True,separators=(",",":"))+"\n")
show("00-ids.rs",len(data),"&[\n"+",\n".join(records)+"\n]\n")
