#!/usr/bin/env python3
"""Compare the same selection code at the checkpoint input on two stored output paths."""
from pathlib import Path
import json,runpy
from collections import defaultdict
from statistics import mean

here=Path(__file__).resolve().parent
base=here/"../../GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts"
sim=runpy.run_path(str(base/"04-replay.py"))
traces=sim["read"](here/"07-force.txt")
prompts={line.split()[1]:json.loads(line.split(" ",2)[2]) for line in (here/"03-ids.txt").read_text().splitlines() if line.startswith("IDS ")}
pred={line.split()[1]:json.loads(line.split(" ",2)[2]) for line in (here/"07-force.txt").read_text().splitlines() if line.startswith("PREDICTIONS ")}
local={}
fixed={}
vendor=defaultdict(list)
for line in (here/"04-boundary.txt").read_text().splitlines():
    a=line.split(" ")
    if a[0]=="POLICY":
        policy=a[1]
    if a[0]=="OUTPUT" and a[2]=="hf":
        truth=json.loads(line.split(" ",4)[4])
        assert local.setdefault(a[1],truth)==truth
    if a[0]=="BORDER" and a[2]=="hf" and policy=="eight":
        assert fixed.setdefault(a[1],int(a[4]))==int(a[4])
for line in (here/"03-vllm.txt").read_text().splitlines():
    if line.startswith("COUNTERS "):
        _,name,rep,raw=line.split(" ",3)
        vendor[name].append(json.loads(raw)["num_drafts_total"])
assert len(pred)==len(traces)==6 and len(vendor)==3
print("case arm target_correct first_disagreement seven_prefix_counts width8_passes single_tail progress_per_pass logged_spec_rounds")
ordered=defaultdict(list)
for case in ("code","prose","math"):
    assert len(vendor[case])==3 and len(set(vendor[case]))==1
    for arm in ("local","forced"):
        name=case+"-"+arm
        d=traces[name]
        truth=d["truth"]
        assert d["prompt"]==prompts[case]["prompt"]
        assert truth==(prompts[case]["generated"] if arm=="forced" else local[case])
        assert len(pred[name])==len(truth)
        wrong=[i for i,(x,y) in enumerate(zip(pred[name],truth)) if x!=y]
        if arm=="local":
            assert not wrong
        # A width 8 evaluation returns the accepted prefix plus one target token.
        steps=0
        single=0
        i=0
        while i<len(truth)-1:
            # runner.rs dispatches a final one-token tail via step_m1_taps.
            # Its time belongs to verification but it does not increment stats.rounds.
            single+=int(i==len(truth)-2)
            i+=sim["progress"](d,i)
            steps+=1
        count=[sum(g[1:j+1]==truth[i+1:i+1+j] for i,(g,_,_) in enumerate(d["trace"])) for j in range(1,8)]
        vendor_rounds=vendor[case][0]
        ref=vendor_rounds if arm=="forced" else fixed[case]
        if arm=="local":
            assert ref+single==steps,(case,steps,ref,single)
        ordered[arm].append(steps)
        print(case,arm,len(truth)-len(wrong),wrong[0] if wrong else "-",count,steps,single,159/steps,ref)
    ordered["vendor"].append(vendor[case][0])
for arm,v in ordered.items():
    print(arm,"rounds",v,sum(v),"tokens per round",477/sum(v))
print("Vendor counts are speculative scheduler rounds and may include work beyond the cap.")
print("local minus vLLM",sum(ordered["local"])-sum(ordered["vendor"]),"rounds")
print("local minus same proposer on external trajectory",sum(ordered["local"])-sum(ordered["forced"]),"rounds")
print("same external trajectory minus vLLM",sum(ordered["forced"])-sum(ordered["vendor"]),"rounds")
