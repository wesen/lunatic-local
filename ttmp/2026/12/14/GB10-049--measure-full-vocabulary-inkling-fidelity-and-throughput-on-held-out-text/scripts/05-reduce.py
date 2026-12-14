"""Check warmed graph predictions against the exact histories used for eager scoring."""
import itertools, json, runpy, statistics, sys
from pathlib import Path
from collections import defaultdict
here=Path(__file__).resolve().parent
data=runpy.run_path(str(here/"04-reduce.py"))
_,pred=data["load_native"]()
ids=json.loads((here/"00-ids.json").read_text())
times=defaultdict(dict)
orders=defaultdict(list)
masks=[15,int(sys.argv[2]) if len(sys.argv)>2 else 14,0]
for line in data["lines"](sys.argv[1] if len(sys.argv)>1 else "05-speed.txt.gz"):
    if line.startswith("TRIAL "):
        _,b,m=line.split()
        block,mask=int(b),int(m)
        orders[block].append(mask)
        assert mask in masks
        arm=False
    if line.startswith("ARM "):
        assert int(line.split()[1])==mask and not arm
        for bit,flag in enumerate(["fp8_dense_in","mxfp8_wo","fp8_unembed","kv_fp8"]):
            assert flag+": "+str(bool(mask & (1<<bit))).lower() in line
        arm=True
    if line.startswith("CLOCK "):
        _,m,source,pf_ns,step_ns,out=line.split(" ",5)
        assert int(m)==mask and arm
        row=times[block,mask]
        assert source not in row
        target=pred["clipped"+str(mask)]
        expected=[target[source,j,ids[source][j]] for j in range(256,512)]
        actual=json.loads(out)
        assert len(actual)==256
        row[source]=int(pf_ns),int(step_ns),sum(x==y for x,y in zip(actual,expected))
assert sorted(tuple(x) for x in orders.values())==list(sorted(itertools.permutations(masks)))
assert all(list(row)==list(ids) for row in times.values()) and len(times)==len(orders)*len(masks)
for mask in masks:
    exact=sum(t[2] for (b,m),r in times.items() if m==mask for t in r.values())
    print("PARITY",mask,exact,"of",len(orders)*256*len(ids))
for group in [*ids,"all"]:
    for metric,i,n in [("prefill",0,255),("steps",1,256)]:
        blocks=defaultdict(list)
        for (block,mask),row in sorted(times.items()):
            samples=[t[i] for s,t in row.items() if group=="all" or group==s]
            rate=n*len(samples)*1e9/sum(samples)
            blocks[mask].append(rate)
        for m in masks:
            rates=blocks[m]
            diffs=[100*(r/c-1) for r,c in zip(rates,blocks[15])]
            print(metric,group,m,"pooled_tps",statistics.harmonic_mean(rates),
                  "paired_pct",statistics.mean(diffs),"sd",statistics.stdev(diffs),
                  "min",min(diffs),"max",max(diffs),"rates",*rates)
