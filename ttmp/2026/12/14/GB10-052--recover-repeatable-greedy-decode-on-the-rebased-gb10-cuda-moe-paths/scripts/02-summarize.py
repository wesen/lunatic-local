"""Count stale and partially computed dot products in the captured launch probe."""
from collections import Counter
from pathlib import Path
import hashlib,sys
raw=Path(sys.argv[1]).read_bytes()
print("SHA256",hashlib.sha256(raw).hexdigest())
s=raw.decode()
original,corrected=s.split("\nORIGINAL\n")[1].split("\nCORRECTED\n")
for name,part in [("before",original),("after",corrected)]:
    seen=set()
    sums=Counter()
    for line in part.splitlines():
        if not line.startswith("DOT "):continue
        _,symbol,*fields=line.split()
        a=dict(f.split("=",1) for f in fields)
        m,serial,spin,count,bad,stale=(int(a[k]) for k in ("m","serial","spin","total","bad","stale"))
        assert m in (1,4) and serial in (0,1) and spin in (0,2048)
        assert 0<=stale<=bad<=count==256*m
        k=symbol,m,serial,spin
        assert k not in seen
        seen.add(k)
        sums[symbol,serial,spin,"total"]+=count
        sums[symbol,serial,spin,"bad"]+=bad
        sums[symbol,serial,spin,"stale"]+=stale
        if serial or name=="after":assert bad==0
    expected={"qsc_gemv_"+fmt+"_"+rows for fmt in ("f32","bf16","f16") for rows in ("m4","1r_m4")}
    assert len(seen)==48 and {k[0] for k in seen}==expected
    for serial in (1,0):
        for spin in (0,2048):
            nkeys=("total","bad","stale")
            print("GROUP",name,"serial",serial,"spin",spin,*nkeys,
                *(sum(sums[sym,serial,spin,k] for sym in expected) for k in nkeys))
            for sym in sorted(expected):
                print("KERNEL",name,"serial",serial,"spin",spin,sym,*[sums[sym,serial,spin,k] for k in nkeys])
    n=sum(v for k,v in sums.items() if k[-1]=="bad")
    assert "TOTAL bad="+str(n) in part.splitlines()
    print("OVERALL",name,sum(v for k,v in sums.items() if k[-1]=="total"),n)
