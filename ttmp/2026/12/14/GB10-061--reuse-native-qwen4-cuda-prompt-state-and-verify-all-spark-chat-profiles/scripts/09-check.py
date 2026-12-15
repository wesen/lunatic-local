"""Compare SSE digests, cache hits and decision answers for captured profiles."""
import json,sys
from pathlib import Path
def parse(path):
    runs={}
    for line in Path(path).read_text().splitlines():
        if line.startswith("MODEL "):
            run=runs[line.split()[1]]={}
        if line.startswith("CASE "):
            _,label,n,h,out,ms,digest=line.split()
            run[label]=(int(n),int(h),float(ms),digest)
        if line.startswith(("decisions ","systemone ")):
            api,status,data=line.split(" ",2)
            assert status=="200"
            run[api]=json.loads(data)["answers"]
    return runs
before=parse("01-base.txt")
after=parse(sys.argv[1])
assert set(after)==({"q4"} if len(sys.argv)>2 else set(before))
for model,r in after.items():
    for a,b in [("cold","repeat"),("append_cold","append")]:
        assert r[a][1]==0 and r[b][1]>0 and r[a][3]==r[b][3],(model,a,b)
    assert r["miss"][1]==0 and r["edit"][3]!=r["cold"][3]
    print(model,*(r[k][:3] for k in ("cold","repeat","append","append_cold")))
    print("changed vs baseline",[k for k in r if (r[k][-1] if isinstance(r[k],tuple) else r[k]) != (before[model][k][-1] if isinstance(r[k],tuple) else before[model][k])])
