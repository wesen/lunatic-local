#!/usr/bin/env python3
"""Charge each interval once, in order of kernel launch. Separate committed rows and drafted candidates."""
from collections import Counter,defaultdict
import gzip,json,statistics,sys
from pathlib import Path

def charge(g):
    n=g["nodes"]
    names=[r[0] for r in n]
    accept=names.index("q4_df2_accept_advance")
    init=names.index("q4_df2_init_block8")
    head=max(i for i,k in enumerate(names[:accept]) if "gemm" in k)
    assert init>accept>head
    times=Counter()
    kernel=Counter()
    end=0
    overlap=0
    for i,(k,s,e,x,y,z,reg,shared) in enumerate(n):
        if i>=init:
            group="draftAtt" if k.startswith("q4_df2_attn_ring") else "draftRest"
        elif i>=accept:group="commit"
        elif i>=head:group="lmHead" if i==head else "sample"
        elif k.startswith("ink2_nvfp4_w13"):group="w13"
        elif k.startswith("ink2_nvfp4_w2"):group="w2"
        elif k.startswith(("ink2_nvfp4","ink2_moe","q4_moe")):group="router"
        elif "hc_" in k:group="hc"
        elif k.startswith("q4_qsa"):group="qsa"
        elif k.startswith("q4_gdn"):group="gdn"
        elif "gemm" in k:group="gemm"
        else:group="other"
        dt=max(0,e-max(s,end))
        kernel[k]+=dt
        overlap+=e-s-dt
        times[group]+=dt
        times["gap"]+=max(0,s-end)
        end=max(end,e)
    assert end==g["span_ns"]==sum(times.values())
    times["span"]=end
    times["overlap"]=overlap
    return times,kernel

def report(file):
    groups=defaultdict(list)
    with gzip.open(file) as fd:graphs=json.load(fd)
    print(file,len(graphs),"graphs")
    for g in graphs:
        t,k=charge(g)
        groups[g["prompt"],g["width"],g["dense"]].append((g,t,k))
    fields="span w13 w2 router gemm hc gdn qsa other lmHead sample commit draftAtt draftRest gap overlap".split()
    print("case width dense runs produced_per_graph throughput",*fields,"(ms means)")
    for key,rows in sorted(groups.items()):
        total=sum((t for _,t,_ in rows),Counter())
        produced=sum(g["produced"] for g,_,_ in rows)
        print(*key,len(rows),round(produced/len(rows),3),round(produced*1e9/total["span"],3),
              *(round(total[c]/len(rows)*1e-6,4) for c in fields))
    for key,rows in sorted(groups.items()):
        if key[0]!="structured":continue
        ksum=sum((k for _,_,k in rows),Counter())
        print("RANK",*key," ".join(f"{k}={v*1e-6/len(rows):.4f}" for k,v in ksum.most_common(12)))
    struct=[(g,t) for key,rows in sorted(groups.items()) if key[0]=="structured" for g,t,k in rows]
    total=sum((t for _,t in struct),Counter())
    ids=sum(g["produced"] for g,t in struct)
    print("STRUCT graphs",len(struct),"produced_before_cap",ids,"span_ms",total["span"]*1e-6,
          "effective rate over graph spans",ids*1e9/total["span"])
    for field in fields:
        print(field,round(total[field]*1e-6/len(struct),4), "ms per round", round(100*total[field]/total["span"],3),"%")

if __name__ == "__main__":
    for path in sys.argv[1:]:report(Path(path))
