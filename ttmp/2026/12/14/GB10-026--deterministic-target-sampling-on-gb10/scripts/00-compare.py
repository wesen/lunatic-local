#!/usr/bin/env python3
"""Compare two replayed rows and evaluate the ideal top-20 draw in Python double precision."""
from array import array
from hashlib import sha256
from pathlib import Path
import math,sys

here=Path(__file__).resolve().parent
def read(mode,fmt,code):
    raw=(here/f"00-{mode}.{fmt}").read_bytes()
    data=array(code,raw)
    if sys.byteorder != "little": data.byteswap()
    print(mode,fmt,len(data),sha256(raw).hexdigest())
    return data

for fmt,code in [("bf16","H"),("f32","f")]:
    draft,plain = (read(mode,fmt,code) for mode in ["draft","plain"])
    assert len(draft)==len(plain)
    mismatch=[i for i,(a,b) in enumerate(zip(draft,plain)) if a!=b]
    print(fmt,"unequal",len(mismatch), "first",[(i,draft[i],plain[i]) for i in mismatch[:4]])
for mode,row in [("draft",draft),("plain",plain)]:
    temp,k,p=0.6,20,0.95
    ti=sorted(range(len(row)),key=lambda j:-row[j])[:k]
    mx=row[ti[0]]
    assert all(math.isfinite(x) for x in row)
    w=[math.exp((row[j]-mx)/temp) for j in ti]
    mass=sum(w)
    n=next(j+1 for j in range(k) if sum(w[:j+1])>=p*mass)
    u=0.7772482633590698 # GB10-024/06-prefix.py at zero-based offset 5683
    chosen=next(ti[j] for j in range(n) if sum(w[:j+1])>=u*sum(w[:n]))
    print(mode,"top",[(i,round(row[i],7),round(weight/mass,7)) for i,weight in zip(ti,w)])
    print(mode,"nucleus",n,"u",u,"token",chosen)
    # In a 256-thread block each lane processes 4 consecutive vocabulary positions per sweep.
    m0=max(score for i,score in enumerate(row) if i%1024 <128)
    for name,x in [("global",mx),("warp0",m0)]:
        hist=[0]*16
        for v in row: hist[min(15,max(0,int((x-v)/temp*1.5)))]+=1
        print(name,x,"hist",hist)
