#!/usr/bin/env python3
"""Reconcile each accepted prefix with delivered IDs and the post-commit position."""
from collections import Counter, defaultdict
from pathlib import Path
import gzip, hashlib, runpy, statistics, sys
prior=Path(__file__).resolve().parents[2]/"GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10"/"scripts/02-analyze.py"
cases=runpy.run_path(str(prior))
NO_STOP=cases["NO_STOP"]
BUDGET=2048

def read(path):
    rows=[]
    stream=gzip.open(path,"rt") if path.suffix==".gz" else path.open()
    with stream:
        for line in stream:
            if line.startswith("METRIC draft "):continue
            if line.startswith("WINDOW "):
                p,e,n,first=map(int,line.split()[1:])
                assert "timeline" not in rows[-1] and rows[-1]["count"]==p and rows[-1]["limit"]==n
                rows[-1].update(timeline=[],emitted=e,first=first)
            elif line.startswith("ROUND "):
                _,count,w,prod,pos,dense,periodic,ns=line.split()
                assert dense in ("true","false") and periodic in ("true","false")
                rows[-1]["timeline"].append((int(count),int(w),int(prod),int(pos),dense=="true",periodic=="true",int(ns)))
            else: cases["add_case"](rows,line)
    assert len(rows)==2 and rows[0]["kind"]=="warmup" and rows[1]["name"]=="long_decode_aime26_15"
    for row in rows:
        if row["n"]>1:
            row["data"]=validate(row)
    return rows

def validate(row):
    count=1
    elapsed=0
    result=[]
    emitted=row["emitted"]
    assert emitted==row["n"]+int(row["stop"]!=NO_STOP) and emitted<=row["limit"]
    for c,w,prod,new,dense,periodic,ns in row["timeline"]:
        start=row["count"]+c-1
        assert c==count and c<emitted and 1<=prod<=w<=16 and new==start+prod
        assert dense==(start<BUDGET) and (not dense or start+w<=BUDGET)
        assert w in (4,8,12,16) or start+w==BUDGET
        assert ns>elapsed
        sink=min(prod,emitted-c)
        delivered=min(prod,row["n"]-c)
        assert 0<=delivered<=sink
        result.append((start,w,prod,delivered,ns-elapsed,periodic))
        count+=sink
        elapsed=ns
    assert len(result)==row["rounds"] and count==emitted
    assert sum(t[2]-1 for t in result)==row["acc"]
    assert sum(t[1]-1 for t in result)==row["draft"]
    assert sum(t[3] for t in result)==row["n"]-1
    # The f64 seconds field was formatted as decimal, while per-round times are integer ns.
    assert elapsed<=round(row["verify"]*1e9)+1
    assert 0<=row["first"]<=len(result)
    if row["first"]<len(result):
        index=row["first"]
        assert row["timeline"][index][0]>=row["limit"]-2048
        assert not index or row["timeline"][index-1][0]<row["limit"]-2048
    return result

def report_group(label,items):
    w=Counter(x[1] for x in items)
    n=len(items)
    acc=sum(x[2]-1 for x in items)
    drafted=sum(x[1]-1 for x in items)
    delivered=sum(x[3] for x in items)
    micros=[x[4]/1000 for x in items]
    seconds=sum(x[4] for x in items)*1e-9
    print(label,n,delivered,acc,drafted,round(acc/drafted,6) if drafted else "-",round(delivered/n,6),
          round(seconds*1e3/n,6),round(statistics.median(micros)/1000,6),round(delivered/seconds,6),
          sum(x[5] for x in items),dict(sorted(w.items())))

def report(row):
    data=row["data"]
    print("ID",row["name"],row["seed"],row["count"],row["n"],row["stop"],"source",
          hashlib.sha256(str(row["prompt"]).encode()).hexdigest(),
          "response",hashlib.sha256(str(row["output"]).encode()).hexdigest())
    total=row["verify"]
    mean=total/len(data)
    print("CLOCK prefill_s",row["prefill"],"loop_s",total,"runner_s_incl_prints",row["wall"],
          "loop_minus_rows_ns",round(total*1e9)-sum(x[4] for x in data),
          "decode_rate",(row["n"]-1)/total,"ms_per_round",1000*mean)
    print("COLUMNS group rounds delivered accepted drafted acceptance delivered_per_round avg_ms median_ms intervals_s periodic widths")
    report_group("all",data)
    if row["first"]<len(data):report_group("profile",data[row["first"]:])
    for key,field in [("width",lambda x: x[1]),("context",lambda x: x[0]//BUDGET*BUDGET),
                      ("phase,width",lambda x: (0 if x[0]<BUDGET else 1<<(x[0].bit_length()-1),x[1]))]:
        groups=defaultdict(list)
        for t in data:groups[field(t)].append(t)
        for k,v in sorted(groups.items()):
            report_group(key+"="+str(k).replace(" ",""),v)

if __name__=="__main__":
    reference=None
    for p in map(Path,sys.argv[1:]):
        print("FILE",p.name,hashlib.sha256(p.read_bytes()).hexdigest())
        warmup,row=read(p)
        report(row)
        if reference is None:
            reference=warmup,row
        else:
            for a,b in zip(reference,(warmup,row)):
                index=cases["compare"](a,b)
                print("MATCH",a["name"],index,"same_schedule",
                      [x[:-1] for x in a["timeline"]]==[x[:-1] for x in b["timeline"]])
                assert index==-1
