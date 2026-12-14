#!/usr/bin/env python3
"""Compare observations on fixed causal histories and the intermediate bitwise comparison."""
from pathlib import Path
import hashlib, re
d=Path(__file__).resolve().parent
def get(name):
    b=(d/(name+".txt")).read_bytes()
    print("LOG",name,hashlib.sha256(b).hexdigest())
    return b.decode()
def rows(name):
    s=get(name)
    r=re.findall(r"PAIR (\d+) slot=(\d+) seq=(\d+) pair=(\d+) read=(\d+) cos_seq=([\d.]+)",s)
    assert [(int(i),int(j)) for i,j,*_ in r]==[(i,j) for i in range(5) for j in range(2)]
    assert all(p==v for i,j,c,p,v,cos in r)
    same=sum(c==p for i,j,c,p,v,cos in r)
    cosines=[float(row[-1]) for row in r]
    print("PAIR",name,len(r),"equal_greedy",same,"cosine_range",min(cosines),max(cosines))
    return [(i,j,c) for i,j,c,*_ in r],same
def stages(name,s):
    items=re.findall(r"(SAME|DIFF) (\d+/\d+/\w+) (?:\d+/)?(\d+)",s)
    names=[(n,size) for kind,n,size in items]
    diffs=[n for kind,n,size in items if kind=="DIFF"]
    print("MARKS",name,len(items),"different",len(diffs),"first",diffs[:1])
    assert items
    return names,diffs
a,x=rows("01-trace")
b,y=rows("03-rows")
assert a==b and x<y==len(a)
base,wrong=stages("untouched",get("02-kv"))
assert wrong[0]=="0/0/i_gate"
one,two=get("02-q8").split("TWO_ROWS 1")
assert stages("single-row",one)==(base,[])
assert stages("two-rows",two)==(base,wrong)
assert stages("packed",get("03-fixed"))==(base,[])
assert "missing row at Some(16)" in get("03-red")
s=get("03-both")
assert "test result: ok. 1 passed;" in s and "test result: ok. 4 passed;" in s
print("PASS")
