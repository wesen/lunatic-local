#!/usr/bin/env python3
"""Compare ABBA at constant proposal schedule. All output rates use delivered intervals."""
from pathlib import Path
import runpy,sys
d=Path(__file__).resolve().parent
api=runpy.run_path(str(d/"02-timeline.py"))

def report(paths):
    runs={}
    for name,p in zip(("a1","b1","b2","a2"),paths,strict=True):
        runs[name]=warmup,row=api["read"](p)
        for ref,test in zip(runs["a1"],runs[name],strict=True):
            assert api["cases"]["compare"](ref,test)==-1
            assert [r[:-1] for r in ref["timeline"]]==[r[:-1] for r in test["timeline"]]
        print("CHECKED",name,row["n"],row["rounds"],row["acc"],row["draft"],
              "verify_s",row["verify"],"delivered_per_s",(row["n"]-1)/row["verify"])
    intervals=runs["a1"][1]["n"]-1
    def measure(name,filter_row):
        numbers={}
        for key,(_,r) in runs.items():
            rows=[x for x in r["data"] if filter_row(x)]
            n=sum(x[3] for x in rows)
            if not n:return
            ns=sum(x[4] for x in rows)
            if name=="all":
                assert n==intervals
                ns=r["verify"]*1e9
            numbers[key]=ns
        a=numbers["a1"]+numbers["a2"]
        b=numbers["b1"]+numbers["b2"]
        print("POOL",name,"rounds",len(rows),"intervals",n,
              "rates",2*n*1e9/a,2*n*1e9/b,"pct",100*(a/b-1),
              "saved_s",(a-b)/2e9,"pair_pct",
              *(100*(numbers["a"+k]/numbers["b"+k]-1) for k in ("1","2")))
    measure("all",lambda x:True)
    budget=api["BUDGET"]
    measure("dense",lambda x:x[0]<budget)
    measure("sparse",lambda x:x[0]>=budget)
    measure("last",lambda x:x[0]>=runs["a1"][1]["count"]+intervals-budget)
    for w in (4,8,12,16):measure(f"sparse{w}",lambda x:x[0]>=budget and x[1]==w)

if __name__=="__main__":
    if len(sys.argv)==1:
        report([d/"01-base.txt.gz"]*4)
    else:
        report([d/p for p in sys.argv[1:]])
