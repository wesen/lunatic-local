#!/usr/bin/env python3
"""Compare exact prompt and generated IDs with local plain and stock FP8 greedy sequences."""
from collections import defaultdict
import json
from pathlib import Path
import sys

def equal_prefix(a,b):
    return next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))

def read(path):
    rows=defaultdict(lambda:defaultdict(dict))
    for line in path.read_text().splitlines():
        if line.startswith("MODE "):
            key=line.split()[1]
        if line.startswith("ROW "):
            _,kind,name,pf,verify,r,a,d,pair=line.split(" ",8)
            ids,j=json.JSONDecoder().raw_decode(pair)
            out=json.loads(pair[j:])
            assert name not in rows[key][kind]
            rows[key][kind][name]=(ids,out,float(verify),int(r),int(a),int(d))
    return rows

def compare(path,original):
    for key,row in read(path).items():
        assert row["draft"].keys()==row["plain"].keys()
        parity,unchanged=0,0
        print("CASE", path.name, key)
        for name,(ids,out,v,r,a,d) in row["draft"].items():
            inp,plain,pv,_,_,_=row["plain"][name]
            ref=original.get(name)
            assert ids==inp and (ref is None or ids==ref[0])
            parity+=out==plain
            unchanged+=ref is not None and ref[1]==plain
            print(name,"n",len(out),"prefix",equal_prefix(out,plain),
                  "orig_plain",ref is not None and ref[1]==plain,
                  "tg",round((len(out)-1)/v,3),round((len(plain)-1)/pv,3),
                  "rounds",r,"accepted",a,"guesses",d)
        print("SCORE",path.name,key,parity,"/",len(row["plain"]),"original plain",unchanged)

if __name__=="__main__":
    original=read(Path(sys.argv[1]))["baseline"]["plain"]
    for f in sys.argv[1:]:
        compare(Path(f),original)
