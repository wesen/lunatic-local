#!/usr/bin/env python3
"""Combine two complete reductions, including slow first trials. Pool by real elapsed time."""
import statistics, sys, re
from pathlib import Path
def get(path):
    s=Path(path).read_text()
    series=re.findall(r"^RUN ([ab][12]) (\w+) ([a-f0-9]{64}) tps ([\d.]+)",s,re.M)
    assert [i[0] for i in series]==["a1","b1","b2","a2"]
    digest,=re.findall("^REQUEST_AND_ANSWER (.+)$",s,re.M)
    return series,digest
first,df=get(sys.argv[1])
rev,dr=get(sys.argv[2])
assert df==dr
print("MATCH",df)
tag,other="hc38","score39"
seen={}
data={tag:[],other:[]}
gains=[]
for seq,expected in [(first,[tag,other,other,tag]),(rev,[other,tag,tag,other])]:
    assert [i[1] for i in seq]==expected
    for name,tree,sha,tps in seq:
        assert seen.setdefault(tree,sha)==sha
        data[tree].append(float(tps))
    for pair in [seq[:2],seq[2:]]:
        v={tree:float(rate) for _,tree,sha,rate in pair}
        g=100*(v[other]/v[tag]-1)
        gains.append(g)
        print("PAIR",pair[0][1],"first",v[tag],v[other],"delta_pct",g)
assert len(set(seen.values()))==2
for name,row in data.items():
    print("RATE",name,seen[name],"pooled",statistics.harmonic_mean(row),"median",statistics.median(row))
print("POOLED_PCT",100*(statistics.harmonic_mean(data[other])/statistics.harmonic_mean(data[tag])-1),
      "MEDIAN_PAIRED_PCT",statistics.median(gains))
