"""Cross-check reduced counts and compare every two-slot result directly with a fixed one-slot run."""
import collections,gzip,hashlib,json,runpy
from pathlib import Path
here=Path(__file__).resolve().parent
raw=(here/"05-paired.txt.gz").read_bytes()
print("TRANSCRIPT_SHA256",hashlib.sha256(raw).hexdigest())
runs=runpy.run_path(str(here/"03-reduce.py"))["sections"](gzip.decompress(raw).decode())
base={}
for (system,trial),rows in runs.items():
    totals=collections.Counter()
    mismatches=collections.Counter()
    for line in rows:
        if line.startswith("MODE "):
            mode=line.split()[1]
            inputs={}
        elif line.startswith("INPUT "):
            _,name,text=line.split(" ",2)
            inputs[name]=tuple(json.loads(text))
        elif line.startswith("RESULT "):
            _,case,name,slot,rounds,prefill,elapsed,text=line.split(" ",7)
            ids=json.loads(text)
            key=(mode.startswith("sample"),inputs[name],len(ids))
            if mode in ("ordinary","sample1","greedy"):
                assert case=="native" and base.setdefault(key,ids)==ids
                totals["ref"]+=1
                continue
            ref=base[key]
            group="draft" if int(rounds) else "ordinary"
            totals[group]+=1
            if ids!=ref:
                i=next(i for i,(x,y) in enumerate(zip(ref,ids)) if x!=y)
                mismatches[group+"_"+name+"_at_"+str(i)]+=1
            else:
                totals[group+"_match"]+=1
    print("MATRIX",system,trial,"self",totals["ref"],"ordinary",totals["ordinary_match"],totals["ordinary"],
          "draft",totals["draft_match"],totals["draft"],"differences",dict(mismatches))
print("DISTINCT_REF_KEYS",len(base))
text=(here/"05-summary.txt").read_text().splitlines()
for tag,end in [("DUPLICATE","1"),("PERMUTE","True")]:
    rows=[r for r in text if r.startswith(tag+" ")]
    assert rows and all(s.split()[-1]==end for s in rows)
    print(tag,"matched",len(rows))
