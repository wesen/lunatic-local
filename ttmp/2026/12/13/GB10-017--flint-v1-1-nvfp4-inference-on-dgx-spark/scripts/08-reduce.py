#!/usr/bin/env python3
"""Compare identical conditioning IDs across grouped prefill paths without tolerances."""
from pathlib import Path
from statistics import median
import ast,sys

def common(a,b):
    return next((i for i,(x,y) in enumerate(zip(a,b,strict=True)) if x!=y),len(a))

def reduce(lines,policies):
    sections={}
    for line in lines:
        if line.startswith("POLICY "):
            mode=line.split()[1]
            assert mode not in sections
            sections[mode]=dict(gold=[],probes={},free={},checks=[])
        if line.startswith("GOLD "):
            sections[mode]["gold"].append(line)
        if line.startswith("FREE "):
            _,name,rest=line.split(" ",2)
            ids=ast.literal_eval(rest[:rest.index("]")+1])
            sections[mode]["free"][name]=ids
        if line.startswith("FORCED "):
            _,p,i,act,ref,cos,rel,high,diff,delta,top=line.split(" ",10)
            sections[mode]["probes"].setdefault(int(p),[]).append((int(i),int(act),int(ref),float(cos),float(rel),float(high),int(diff),float(delta)))
        if line.startswith("ROWS "):
            _,p,secs,ids=line.split(" ",3)
            sections[mode]["checks"].append((int(p),float(secs),ast.literal_eval(ids)))
    assert list(sections)==policies
    for k,s in sections.items():
        assert s["gold"]==sections[policies[0]]["gold"] and len(s["gold"])==16
        ids=[int(row.split()[2]) for row in s["gold"]]
        assert s["free"]["stepped"]==ids
        f=s["free"]["grouped"]
        print("FREE",k,common(ids,f),sum(a==b for a,b in zip(ids,f,strict=True)),len(ids))
        assert s["checks"][0][2]==ids
        assert [p for p,_,_ in s["checks"][1:]]==list(s["probes"])
        for p,secs,act in s["checks"][1:]:
            result=s["probes"][p]
            assert [x[0] for x in result]==list(range(16))
            assert [x[1] for x in result]==act and [x[2] for x in result]==ids
            flips=[i for i,x,y,*_ in result if x!=y]
            print("PART",k,p,"ms",round(1000*secs,5),"flips",flips,
                  "min_cos",min(x[3] for x in result),"med_rel",median(x[4] for x in result),
                  "max_abs",max(x[5] for x in result),"different",sum(x[6] for x in result))
            if p in (0,1): assert not any(x[6] for x in result)
            if p==512: assert common(ids,f)==common(ids,act)

if __name__=="__main__":
    lines=Path(sys.argv[1]).read_text().splitlines()
    if any(s.startswith("POLICY ") for s in lines):
        reduce(lines,["stock","dense","expert","both"])
    else:
        # Probe the parser with the earlier two independent executions.
        reduce([s.replace("NO_GRAPH ","POLICY ") if s.startswith("NO_GRAPH ") else s for s in lines],["0","1"])
