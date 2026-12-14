#!/usr/bin/env python3
"""ABBA comparison with the same independent target as 01-reduce.py. Omit the prime from pooled rates."""
import hashlib,runpy,statistics,sys,tempfile
from pathlib import Path

here=Path(__file__).resolve().parent
reader=runpy.run_path(str(here/"01-reduce.py"))["read"]
plain=reader(here/"00-plain.txt")["base"]["plain"]
path=Path(sys.argv[1])
trials=path.read_text().split("\nTRIAL ")[1:]
print("SHA256",path.name,hashlib.sha256(path.read_bytes()).hexdigest())
assert len(trials)==4
samples={}
with tempfile.TemporaryDirectory(dir=here) as tmp:
    for key,trial in zip(("a1","b1","b2","a2"),trials):
        line,body=trial.split("\n",1)
        label,mode=line.split()
        assert label==key and mode==dict(a="base",b="slope")[label[0]]
        file=Path(tmp)/(key+".txt")
        file.write_text(body)
        rows=reader(file)[mode]["draft"]
        assert list(rows)==list(plain)
        for k,row in rows.items():assert row[:2]==plain[k][:2],(key,k)
        cpu=[list(map(int,l.split()[1:])) for l in body.splitlines() if l.startswith("cpu ")]
        assert len(cpu)==2
        delta=[b-a for a,b in zip(*cpu)]
        print("TRIAL",key,"equal IDs",sum(len(r[1]) for r in rows.values()),
              "busy",round(100*(1-(delta[3]+delta[4])/sum(delta[:8])),3))
        samples[key]=rows

def report(name,keys):
    n=sum(len(plain[k][1])-1 for k in keys)
    vals={label:n/sum(rows[k][2] for k in keys) for label,rows in samples.items()}
    rounds=[sum(rows[k][3] for k in keys) for rows in samples.values()]
    a,b=[statistics.median([vals[x+"1"],vals[x+"2"]]) for x in ("a","b")]
    print(name,n,"rounds",rounds,"ABBA"," ".join(f"{x:.4f}" for x in vals.values()),
          "median",round(a,4),round(b,4),"gain_pct",round((b/a-1)*100,3),
          "paired_pct",*[round((vals["b"+i]/vals["a"+i]-1)*100,3) for i in ("1","2")])
for k in plain:report(k,[k])
report("all_warm",list(plain)[1:])
report("without_jsonl",[k for k in plain if k not in ("prime","structured")])
