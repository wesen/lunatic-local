#!/usr/bin/env python3
"""Verify the grading channel corresponds to returned assistant content and account for draft work."""
from collections import Counter
from pathlib import Path
import runpy,sys
m=runpy.run_path(str(Path(__file__).with_name("02-score.py")))
for f in sys.argv[1:]:
    rows=m["read"](Path(f))
    name=Path(f).name
    print("MODE",name,Counter(r["mode"] for r in rows.values()))
    print("FINISH",name,Counter((r["finish"],r["ids"][-1]) for r in rows.values()))
    lengths=[r["n"] for r in rows.values()]
    print("LENGTH",name,"min",min(lengths),"max",max(lengths),"sum",sum(lengths))
    if "answer_api" in next(iter(rows.values())):
        for row in rows.values():
            u=row["usage"]
            assert row["np"]==u["prompt_tokens"] and row["n"]==u["completion_tokens"]
            assert u["total_tokens"]==row["np"]+row["n"]
        eq=sum(r["answer_api"]==r["answer"] for r in rows.values())
        print("CONTENT_API",name,"exactly_equal",eq,"of",len(rows))
    else:
        assert all(0<=r["accepted"]<=r["drafted"] for r in rows.values())
        print("DRAFT",name,*(k+"="+str(sum(v[k] for v in rows.values())) for k in ("accepted","drafted","rounds","cached")))
    for k,r in rows.items():
        if not r["pass"]:print("FAIL",name,k,m["cases"][k]["expected"],r["answer"])
vals=[x for x in range(42,390) if x%13==0]
print("ARITHMETIC4",len(vals),vals[0],vals[-1],sum(vals))
assert sum(vals)==m["cases"]["arithmetic4"]["expected"]
