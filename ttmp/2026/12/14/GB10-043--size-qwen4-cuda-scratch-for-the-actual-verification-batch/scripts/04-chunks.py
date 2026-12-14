#!/usr/bin/env python3
"""Locate the first length or token difference independently of the allocation checks."""
from pathlib import Path
import sys,runpy
api=runpy.run_path(str(Path(__file__).with_name("03-compare.py")))
for path in sys.argv[1:]:
    print("READ",path)
    table=api["read"](path)
    for b in (2,8,64):
        x=table[b,2048,"old"]
        y=table[b,2048,"fixed"]
        z=table[b,64,"fixed"]
        assert x["steps"]==y["steps"] and x["answers"]==y["answers"]
        assert y["bytes"]==z["bytes"]
        assert x["bytes"]-y["bytes"]==api["expected"][b,2048,"fixed"][4]
        print("MATCHED_DEFAULT_CHUNK",b,"bytes",x["bytes"],y["bytes"],"saved",x["bytes"]-y["bytes"],
              "rows",sum(n*w for n,w,_,_ in x["steps"]),"ids",sum(n*len(t) for n,t in x["answers"].items()))
        assert list(x["answers"])==list(z["answers"])
        for n,large in x["answers"].items():
            small=z["answers"][n]
            j=next((i for i,(a,c) in enumerate(zip(large,small)) if a!=c),min(len(large),len(small)))
            def rounds(r):
                sub=[(w,p,t) for n0,w,p,t in r["steps"] if n==n0]
                assert [w for w,p,t in sub]==[8,16,8]
                assert r["answers"][n][1:]==sum((t for w,p,t in sub),[])
                return [len(t) for w,p,t in sub]
            print("CHUNK",b,n,"common",j,"lengths",len(large),len(small),"rounds",rounds(x),rounds(z),
                  "equal",large==small,"prefix",j==min(len(large),len(small)))
