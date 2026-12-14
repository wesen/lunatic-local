#!/usr/bin/env python3
"""Compare both the final visible transcript and the live positions. Answer stop is inclusive."""
from pathlib import Path
import sys,json,re
for f in sys.argv[1:]:
    lines=Path(f).read_text().splitlines()
    print("FILE",f)
    seen={}
    for line in lines:
        if line.startswith("PP ") or line.startswith("lunatic-local CUDA prefill ("):
            if line.startswith("lunatic"):
                print(line.split(", VRAM")[0]+")")
        if line.startswith("CASE "):
            _,mode,n=line.split()
        if line.startswith(("FOLLOW ","ANSWER ")):
            part,pos,ids=line.split(" ",2)
            seen[n,part,mode]=(int(pos[4:]),json.loads(ids[4:]))
        if line.startswith(("NIAH PASS=","Long-ctx")):
            print(mode,n,line.split(" | VRAM")[0])
    for n in sorted(set(x[0] for x in seen),key=int):
        for k in ("ANSWER","FOLLOW"):
            a,p=seen[n,k,"plain"]
            b,q=seen[n,k,"df2"]
            common=next((i for i,(x,y) in enumerate(zip(p,q)) if x!=y),min(len(p),len(q)))
            print(n,k,"pos",a,b,"tokens",len(p),len(q),"equal",p==q,"common_prefix",common,
                  "matches",sum(x==y for x,y in zip(p,q)))
            if "final" in f:
                assert p==q and k in ("ANSWER","FOLLOW")
                if k=="FOLLOW":assert a==b and len(p)==128
    assert len(seen)==8
