#!/usr/bin/env python3
"""Apply the published uniform expert-count formula to the archived local GB10 route traces."""
from contextlib import redirect_stdout
from pathlib import Path
import hashlib, io, runpy, statistics
from collections import Counter,defaultdict
here=Path(__file__).resolve().parent
trace=here.parents[1]/"GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts"
for p in ("04-routes.txt","routes.bin.gz","ring.json.gz","04-analyze.py"):
    print("SOURCE",p,hashlib.sha256((trace/p).read_bytes()).hexdigest())
with redirect_stdout(io.StringIO()):
    old=runpy.run_path(str(trace/"04-analyze.py"))
E,K=256,8
def expected(w):
    return E*(1-((E-K)/E)**w)
assert expected(1)==K
print("PASS expected(1) and exact reproduction of the GB10-028 graph and route row checks")
print("PROMPT width dense rounds expected_unique mean_unique predicted_over_measured median_per_graph frac_experts_one_or_two frac_assignments_one_or_two")
by_w=defaultdict(list)
for (prompt,w,dense),rows in sorted(old["groups"].items()):
    counts=sum((r[7] for r in rows),Counter())
    assert sum(n*m for n,m in counts.items())==len(rows)*40*K*w
    small=counts[1]+counts[2]
    n=statistics.mean(x[4] for x in rows)
    print(prompt,w,dense,len(rows),expected(w),n,expected(w)/n,statistics.median(r[4] for r in rows),
          small/sum(counts.values()), (counts[1]+2*counts[2])/(len(rows)*40*K*w))
    by_w[w].extend(rows)
# Layer maxima are necessary for a prediction of whether the A4 threshold is reached.
# Reuse the exact 129-word parser and every width from the replay's chronological trace.
raw=old["raw"]
record=old["record"]
offset=0
peak=defaultdict(Counter)
for line in (trace/"04-routes.txt").read_text().splitlines():
    if not line.startswith("TRACE "):continue
    w=int(line.split()[2])
    for _ in range(40):
        rec=record.unpack_from(raw,offset)
        ids=rec[1:1+w*K]
        offset+=record.size
        for i in range(w):assert len(set(ids[i*K:(i+1)*K]))==K
        peak[w][max(Counter(ids).values())]+=1
assert offset==len(raw)
for w,rows in sorted(by_w.items()):
    n=statistics.mean(x[4] for x in rows)
    visits=sum(peak[w].values())
    assert visits==40*len(rows)
    print("WIDTH",w,"rounds",len(rows),"layers",visits,"expected",expected(w),"measured",n,
          "max_at_least_16",sum(v for k,v in peak[w].items() if k>=16),"maxima",dict(sorted(peak[w].items())))
print("PASS every per-token route has eight distinct IDs. Local inputs only.")
