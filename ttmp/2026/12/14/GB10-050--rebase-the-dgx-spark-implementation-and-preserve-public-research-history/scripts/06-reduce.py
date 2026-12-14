"""Require two fresh paired controls per model/length, plus a separate unpaired precision screen."""
from pathlib import Path
from collections import defaultdict
import statistics, gzip, hashlib, re, sys

def unpack(p):
    b=Path(p).read_bytes()
    if p.endswith('.gz'): b=gzip.decompress(b)
    print("INPUT",Path(p).name,hashlib.sha256(b).hexdigest())
    return b.decode()

def direct(s,n):
    (a,b),=re.findall(r"prompt="+str(n)+r" tok -> pf=([\d.]+) t/s .*?tg128=([\d.]+) t/s",s)
    return float(a),float(b)

def analyze(s):
    sg=s.split("\nPRECISION ")
    rows=defaultdict(list)
    for block in sg[0].split("\nPROMPT ")[1:]:
        h,body=block.split("\n",1)
        suite,ns,tree=h.split()
        n=int(ns)
        if suite=="q4":
            rate,=re.findall(r"pp"+ns+r": [\d.]+s -> ([\d.]+) tok/s",body)
            values=[float(rate)]
        else:values=direct(body,n)
        rows[suite,n].append((tree,values))
    if rows:
        assert set(rows)=={(name,n) for name in ["dense","moe","flint","q4"] for n in [512,4096]}
        for (name,n),r in rows.items():
            assert [tree for tree,_ in r]==["old50","merge50","merge50","old50"]
            for label,data in zip(["pf","tg"],zip(*(v for _,v in r))):
                a,b,c,d=data
                print("RATE",name,n,label,"old",(a+d)/2,"new",(b+c)/2,
                      "pct",100*((b+c)/(a+d)-1),"changes",100*(b/a-1),100*(c/d-1),"runs",*data)
    order=[]
    for section in sg[1:]:
        mode,body=section.split("\n",1)
        order.append(mode)
        (score,pf),=re.findall(r"prefill-vs-step parity \(pp512\): (\d+)/16 exact \(pf ([\d.]+) t/s\)",body)
        print("MODE",mode,"exact",score,"of 16","pp512",pf,"pp4096/tg128",*direct(body,4096))
    assert order==["stock","disabled","dense","routed","both"]

if __name__=="__main__":
    for f in sys.argv[1:]: analyze(unpack(f))
