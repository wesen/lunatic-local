#!/usr/bin/env python3
"""Compare both repaired routes with the original completely serial path."""
from pathlib import Path
import gzip,hashlib,json,runpy
here=Path(__file__).resolve().parent
r=runpy.run_path(str(here/"02-compare.py"))
log=(here/"02-serial.txt").read_text().splitlines()
digests={Path(p).name:h for h,p in (s.split() for s in log if s.endswith(".bin"))}
seen=set()
for s in log:
    if s.startswith("INPUT "):
        _,n,j=s.split(" ",2)
        assert r["history"][int(n)]==json.loads(j)
    if not s.startswith("SERIAL "):continue
    _,slots,n,size,j=s.split(" ",4)
    n=int(n)
    assert slots=="1" and n not in seen
    seen.add(n)
    path=here/"observed"/f"serial-1-{n}-post.bin.gz"
    with gzip.open(path,"rb") as f:b=f.read()
    assert len(b)==int(size)
    assert hashlib.sha256(b).hexdigest()==digests[path.stem]
    for mode,count in [("pre",1),("pre",2),("post",1),("post",2)]:
        ids,data=r["read"](mode,count,n,"-post")
        m=sum(x!=y for x,y in zip(b,b"".join(data),strict=True))
        print("SERIAL",n,mode,count,len(ids),"ids_equal",ids==json.loads(j),"unequal",m,"of",len(b))
        if mode=="post":
            assert m==0 and ids==json.loads(j)
assert seen==r["lengths"]
