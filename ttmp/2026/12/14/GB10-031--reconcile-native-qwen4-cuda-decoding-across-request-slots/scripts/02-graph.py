#!/usr/bin/env python3
"""No-graph correctness is a within-batch check. Leave cross-shape parity to the independent matrix."""
import hashlib, json,sys
from pathlib import Path

logs=[Path(f) for f in sys.argv[1:]]
for path in logs:
    print("LOG",path.name,hashlib.sha256(path.read_bytes()).hexdigest())
    rows={}
    for l in path.read_text().splitlines():
        if l.startswith("CONTROL "):
            _,disabled,mode=l.split()
        if l.startswith("RESULT "):
            _,trial,name,slot,rounds,pf,sec,ids=l.split(" ",7)
            key=mode,trial,name,slot
            assert disabled not in rows.get(key,{})
            rows.setdefault(key,{})[disabled]=json.loads(ids)
    assert len(rows)==12
    for key,pair in sorted(rows.items()):
        assert set(pair)=={"0","1"}
        n=next((i for i,(a,b) in enumerate(zip(pair["0"],pair["1"])) if a!=b),len(pair["0"]))
        print(*key,"match",n,len(pair["0"]),"distinct",len(set(pair["0"])))
        assert len(pair["0"])==len(pair["1"])==16 and pair["0"]==pair["1"]
    print("MATCH",len(rows),"streams",sum(len(x["0"]) for x in rows.values()),"tokens")
