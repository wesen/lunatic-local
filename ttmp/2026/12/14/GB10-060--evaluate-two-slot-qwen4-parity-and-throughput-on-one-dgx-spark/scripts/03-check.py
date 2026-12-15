"""An invented two-token row checks counting only. It is never used as model evidence."""
import contextlib,io,runpy
from pathlib import Path
analyze=runpy.run_path(str(Path(__file__).with_name("03-read.py")))["analyze"]
cases={}
for side,arms in [("ref",["base"]),("forward",["base","both"]),("swapped",["both","base"])]:
    for arm in arms:
        for mode in (["greedy","sampled"] if side=="ref" else ["greedy","draft","sampled"]):
            n=1 if side=="ref" else 2
            j=int(mode=="draft")
            rows=[f"WORKER slots={n} draft={str(bool(j)).lower()}"]+[f"INPUT p{i} [{i}]" for i in range(15)]
            for i in range(15 if n==1 else 16):
                name="native" if n==1 else "pair"+str(i//2)
                slot=0 if n==1 else ((i+int(side=="swapped"))%2)
                rows.append(f"RESULT {name} p{i%15} {slot} {j} 1.0 2.0 [{i%15}, 1]")
            cases[side,arm,mode]=rows
def run():
    b=io.StringIO()
    with contextlib.redirect_stdout(b):analyze(cases,2)
    return b.getvalue()
out=run()
assert out.count("match 16 16 distinct_all 15")==12 and out.count("base 1.0 candidate 1.0 pct 0.0")==3
print("PASS equal fixture in all twelve comparisons. 32 intervals in 32 seconds per pooled group.")
cases["swapped","both","draft"][-1]="RESULT pair7 p0 0 1 1.0 2.0 [0, 2]"
out=run()
assert out.count("match 15 16 distinct_all 14 swap_diff 1")==1 and out.count("SWAP_DIFF")==1
print("PASS changed token detected by both the ordinary and swapped-slot comparisons.")
cases["swapped","both","draft"].pop()
try:run()
except AssertionError:print("PASS truncated pair rejected.")
else:raise AssertionError("missing result accepted")
