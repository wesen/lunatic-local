#!/usr/bin/env python3
"""Charge graph time once using GB10-028. Cross-check every graph with the final CPU window."""
from collections import Counter,defaultdict
from pathlib import Path
import gzip,hashlib,json,runpy,sys
d=Path(__file__).resolve().parent
source=d.parents[1]/"GB10-028--reduce-qwen4-verification-time-on-dgx-spark"/"scripts"
charge=runpy.run_path(str(source/"03-account.py"))["charge"]
api=runpy.run_path(str(d/"02-timeline.py"))
fields="span w13 w2 router gemm hc gdn qsa other lmHead sample commit draftAtt draftRest gap overlap".split()
prefixes=("q4_qsa_indexer_score","q4_qsa_indexer_topk")

def aggregate(graphs):
    groups=defaultdict(list)
    for g in graphs:
        times,kernels=charge(g)
        assert sum(times[k] for k in fields[1:-1])==times["span"]
        for k in (0,g["width"]):groups[k].append((times,kernels))
    print("MEANS_MS width rounds",*fields,"score select")
    for w,pairs in sorted(groups.items()):
        elapsed=Counter()
        kernels=Counter()
        for t,k in pairs:
            elapsed.update(t)
            kernels.update(k)
        n=len(pairs)
        part=[sum(x for k,x in kernels.items() if k.startswith(p)) for p in prefixes]
        print("MEAN",w,n,*(round(x/n/1e6,6) for x in [*(elapsed[k] for k in fields),*part]))
        print("INDEXER",w,"ms_per_graph",sum(part)/n/1e6,"pct_span",100*sum(part)/elapsed["span"])
        if w==0:
            for k,v in kernels.most_common():
                print("NAME",k,"ms_per_graph",v/n/1e6,"pct",100*v/elapsed["span"])
    return sum(g["span_ns"] for g in graphs)

def read(p,log):
    print("SOURCE",p.name,hashlib.sha256(p.read_bytes()).hexdigest(),log.name)
    _,row=api["read"](log)
    events=row["timeline"][row["first"]:]
    graphs=json.load(gzip.open(p))
    assert len(graphs)==len(events)>0
    for g,t in zip(graphs,events,strict=True):
        assert (g["emitted"],g["width"],g["produced"],g["pos"],g["dense"])==t[:5]
        assert g["prompt"]=="late" and not g["dense"]
    total=aggregate(graphs)
    delivered=sum(t[3] for t in row["data"][row["first"]:])
    window=graphs[-1]["start_ns"]+graphs[-1]["span_ns"]-graphs[0]["start_ns"]
    assert total<=window
    print("WINDOW rounds",len(graphs),"delivered",delivered,"gpu_span_ms",total/1e6,
          "between_ms",(window-total)/1e6,"nodes",sum(len(g["nodes"]) for g in graphs))
    return row,events

if __name__=="__main__":
    if len(sys.argv)==1:
        graphs=json.load(gzip.open(source/"ring.json.gz"))
        assert aggregate(graphs)==sum(g["span_ns"] for g in graphs)
        print("PASS",len(graphs),"GB10-028 graph spans and charges")
    else:
        assert len(sys.argv)%2==1
        first=None
        for p,log in zip(sys.argv[1::2],sys.argv[2::2],strict=True):
            row,events=read(d/p,d/log)
            if first:
                assert api["cases"]["compare"](row,first[0])==-1
                assert [t[:-1] for t in events]==[t[:-1] for t in first[1]]
                print("MATCH identical generated IDs, stops and captured rounds")
            else:first=(row,events)
