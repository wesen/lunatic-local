#!/usr/bin/env python3
"""Reconstruct exact touched experts and NVFP4 weight reads by verified prefix length."""
from collections import defaultdict,Counter
import gzip,json,statistics,struct,sys
from pathlib import Path
root=Path(__file__).resolve().parent
raw=gzip.open(root/"routes.bin.gz","rb").read()
record=struct.Struct("<129I")
offset=0
groups=defaultdict(list)
running=[]
for line in (root/"04-routes.txt").read_text().splitlines():
    if line.startswith("TRACE "):
        _,emitted,w,prod,pos,dense,ext,rest=line.split(" ",7)
        block,j=json.JSONDecoder().raw_decode(rest)
        out=json.loads(rest[j:])
        w,prod=int(w),int(prod)
        assert len(block)==w and len(out)==prod and block[1:prod]==out[:prod-1]
        desc=[];unique=[];minimum=[];half=[];counts=Counter()
        for _ in range(40):
            row=record.unpack_from(raw,offset)
            offset+=record.size
            ids=row[1:1+w*8]
            assert max(ids)<256
            hist=Counter(ids)
            assert row[0]==sum((n+7)//8 for n in hist.values()),(row[0],hist)
            desc.append(row[0])
            unique.append(len(hist))
            half.append(len(set(ids[:64])))
            minimum.append(len(set(ids[:prod*8])))
            counts.update(hist.values())
        running.append((w,prod,dense,*map(statistics.mean,(desc,unique,half,minimum)),counts))
    elif line.startswith("METRIC draft "):
        name=line.split()[2]
        assert int(line.split()[5][7:])==len(running)
        for row in running:
            groups[name,row[0],row[2]].append(row)
        running=[]
assert offset==len(raw) and not running
print("workload width dense rounds mean_produced mean_groups mean_active mean_first8 mean_committed logical_GB per_multiplicity")
gb_per_group=2048*512*3*(1/2+1/16)*40*1e-9
for group,rows in sorted(groups.items()):
    prod,desc,unique,half,minimum=[statistics.mean(r[k] for r in rows) for k in [1,3,4,5,6]]
    c=sum((r[7] for r in rows),Counter())
    print(*group,len(rows),*(round(v,5) for v in [prod,desc,unique,half,minimum,desc*gb_per_group]),dict(sorted(c.items())))
with gzip.open(root/"ring.json.gz") as fd: graphs=json.load(fd)
import runpy
saved=sys.argv
sys.argv=sys.argv[:1]
charge=runpy.run_path(str(root/"03-account.py"))["charge"]
sys.argv=saved
rates=defaultdict(list)
for g in graphs:
    key=(g["prompt"],g["width"],str(g["dense"]).lower())
    rates[key].append(charge(g)[0])
print("rate uses matched groups and graph averages in separate runs, GB/s from logical code+scale bytes")
for key,ts in sorted(rates.items()):
    rows=groups[key]
    assert len(ts)==len(rows),(key,len(ts),len(rows))
    assert [g["produced"] for g in graphs if (g["prompt"],g["width"],str(g["dense"]).lower())==key]==[row[1] for row in rows]
    data=sum(r[3] for r in rows)*gb_per_group
    t=sum(v["w13"]+v["w2"] for v in ts)*1e-9
    print(*key,"n",len(ts),"GB_per_graph",round(data/len(ts),4),"ms",round(t*1e3/len(ts),6),"GBps",round(data/t,3))
