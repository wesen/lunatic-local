#!/usr/bin/env python3
"""Verify one record per completed speculative segment and reconcile every histogram."""
from pathlib import Path
import re
import sys
import json
import runpy

source=Path("ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/scripts/02-analyze.py")
api=runpy.run_path(str(source))

def counters(line):
    expr=r"\[spec\] out=(\d+) rounds=(\d+) drafted=(\d+) accepted=(\d+) \(([\d.]+) tok/rnd\) v_ms=([\d.]+) w_hist=(\[.*\]) pf_ms=([\d.]+)"
    n,rounds,draft,acc,progress,verify,widths,pf=re.fullmatch(expr,line).groups()
    h=json.loads(widths)
    n,rounds,draft,acc=map(int,(n,rounds,draft,acc))
    assert len(h)==32 and rounds==sum(h)>0
    assert draft==sum(idx*count for idx,count in enumerate(h))
    assert 0<=n-1<=rounds+acc<=rounds+draft
    return n,rounds,draft,acc,h

def report(path):
    arms={}
    logs={}
    key=None
    for line in path.read_text().splitlines():
        if line.startswith("POLICY "):
            key=line.split()[1]
            assert key not in arms
            arms[key]=[]
            logs[key]={}
        elif line.startswith("ENDPOLICY"):
            key=None
        elif key:
            api["add_case"](arms[key],line)
            if line.startswith("[spec] "):
                name=arms[key][-1]["name"]
                assert name not in logs[key]
                logs[key][name]=counters(line)
    assert list(arms)==["ordinary","quiet","observed"]
    assert not logs["quiet"] and not logs["ordinary"]
    assert len(arms["ordinary"])==5
    for ref,quiet,row in zip(*arms.values(),strict=True):
        assert api["compare"](row,quiet)==api["compare"](row,ref)==-1
        assert quiet["rounds"]==row["rounds"] and quiet["acc"]==row["acc"]
        if row["rounds"]:
            n,rounds,draft,acc,h=logs["observed"].pop(row["name"])
            assert (rounds,draft,acc)==(row["rounds"],row["draft"],row["acc"])
            assert n==len(row["output"])+(row["stop"]!=api["NO_STOP"])
            print("EXACT",row["name"],n,rounds,draft,acc,
                  "past_sink",rounds+acc-n+1,"hist",{i+1:q for i,q in enumerate(h) if q})
    assert not logs["observed"]

if __name__=="__main__":
    if len(sys.argv)>1:
        report(Path(sys.argv[1]))
    else:
        line="[spec] out=4 rounds=1 drafted=3 accepted=3 (3.00 tok/rnd) v_ms=24.7 w_hist="+str([0,0,0,1]+[0]*28)+" pf_ms=2.1"
        assert counters(line)[:4]==(4,1,3,3)
        try:counters(line.replace("drafted=3","drafted=1"))
        except AssertionError: print("PASS truncated emission and corrupt width rejection")
        else:raise AssertionError("bad proposal count accepted")
