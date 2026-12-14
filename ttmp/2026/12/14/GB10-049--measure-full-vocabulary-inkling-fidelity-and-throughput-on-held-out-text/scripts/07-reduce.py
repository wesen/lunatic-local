"""Compare complete-vocabulary rows from two worker call sites and all native releases."""
import math,json,runpy,sys
from pathlib import Path
from collections import defaultdict
from statistics import fmean
here=Path(__file__).resolve().parent
lines=runpy.run_path(str(here/"04-reduce.py"))["lines"]
refs=["ref-bf","ref-fp32"]
data=json.loads((here/"00-ids.json").read_text())
keys=[(s,j,v[j]) for s,v in data.items() for j in range(256,512)]
tables=defaultdict(dict)
hashes={}
api=defaultdict(dict)
for line in lines("06-capture.txt.gz"):
    if line.endswith(".bin") and len(line.split()[0])==64:
        sha,path=line.split()
        hashes[Path(path).stem]=sha
    if line.startswith(("LAST ","VF ")):
        kind,s,j,y,rest=line.split(" ",4)
        key=(s,int(j),int(y))
        if kind=="LAST":name,t="last",int(rest.split()[0])
        else:
            v=json.loads(rest)
            name,t="prefill",int(max(v,key=v.get))
        assert key not in api[name]
        api[name][key]=t
for file in ("04-full.txt.gz","07-score.txt.gz"):
    for line in lines(file):
        if line.startswith("API "):print(line)
        if line.startswith("HASH "):
            _,name,h=line.split()
            if file.startswith("04"):hashes[name]=h
            assert h==hashes[name]
        if line.startswith("ROW "):
            _,ref,s,j,y,truth,name,t,r,q,kl,*extra=line.split()
            if name=="vllm":continue
            k=s,int(j),int(y)
            a,b,r,q,kl=int(truth),int(t),float(r),float(q),float(kl)
            assert k not in tables[ref,name]
            assert all(math.isfinite(i) for i in [q,r,kl])
            if name in api:assert api[name][k]==b==int(extra[0])
            tables[ref,name][k]=(a,b,r,q,kl)
assert set(api)=={"prefill","last"} and len(hashes)==22
assert len(tables)==44 and all(list(v)==keys for v in [*api.values(),*tables.values()])
print("PREFILL_VS_LAST",sum(api["prefill"][k]==api["last"][k] for k in keys),"of",len(keys))
print("FIELDS reference corpus arm count matches NLL ppl full_kl lower_than_last higher_than_last")
for ref in refs:
    for s in ["all",*data]:
        kk=[k for k in keys if s=="all" or k[0]==s]
        report={}
        for (r,name),T in tables.items():
            if r!=ref:continue
            rows=[T[k] for k in kk]
            other=tables[ref,"last"]
            for k,(a,b,x,y,d) in zip(kk,rows):
                RR=tables[ref,ref][k]
                assert (a,x)==(RR[0],RR[2]) and (b,y)==tables[refs[0],name][k][1:4:2]
            ex=sum(a==b for a,b,*_ in rows)
            ce=fmean(t[3] for t in rows)
            dl=fmean(t[4] for t in rows)
            report[name]=dl
            shifts=[T[k][4]-other[k][4] for k in kk]
            print("SCORE",ref,s,name,len(kk),ex,ce,math.exp(ce),dl,sum(x<0 for x in shifts),sum(x>0 for x in shifts))
        best=min((k for k in report if k.startswith("clipped")),key=report.get)
        print("BEST",ref,s,best,report[best],"over_last",report[best]/report["last"])
