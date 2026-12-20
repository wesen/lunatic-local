"""Reduce the Spec-Bench pilot, retaining all mismatches in the denominator."""
import collections, json, sys
from pathlib import Path

def identity(row):
    return row["sha"], row["tokens"], row["finish"]

def rate(rows):
    return 1e9*sum(r["tokens"] for r in rows)/sum(r["ns"] for r in rows)

def choices(row):
    total=collections.Counter()
    for k,v in row["decisions"].items():
        total[k.split("/")[-1]]+=v["0"]
    return total

arms=["plain","base","native","eight","confidence","groups"]
path=Path(sys.argv[1]) if len(sys.argv)>1 else Path(__file__).with_name("pilot.jsonl")
rows=[json.loads(line) for line in path.read_text().splitlines()]
panel=collections.defaultdict(dict)
for r in rows:
    group=panel[r["id"],r["phase"]]
    assert r["arm"] not in group and r["ns"]>0
    group[r["arm"]]=r
ids=sorted(set(q for q,_ in panel))
primed=any(phase.startswith("prime-") for _,phase in panel)
assert len(ids)==13 and len(rows)==len(ids)*len(arms)*(4 if primed else 3)
for i,q in enumerate(ids):
    order=arms[i%len(arms):]+arms[:i%len(arms)]
    if primed:
        assert list(panel[q,"prime-forward"])==order
        assert list(panel[q,"prime-reverse"])==order[::-1]
    else:
        assert list(panel[q,"warm"])==order
    assert list(panel[q,"forward"])==order
    assert list(panel[q,"reverse"])==order[::-1]
pairs=[panel[q,p] for q in ids for p in ("forward","reverse")]
print("total",len(rows),"measured",len(pairs)*len(arms),"prompt IDs",ids)
print("measured with full cache hit",sum(r["cached"]==r["prompt"] for g in pairs for r in g.values()))
print("full hits by arm",{a:sum(g[a]["cached"]==g[a]["prompt"] for g in pairs) for a in arms})
print("all measured outputs matching paired plain",sum(identity(g[a])==identity(g["plain"]) for a in arms for g in pairs))
print("rows with equal cache count across arms",sum(len({r["cached"] for r in g.values()})==1 for g in pairs))
base=rate([g["base"] for g in pairs])
print("arm tokens seconds pooled_completion_tokens_per_second delta_vs_base_pct same_as_paired_plain same_as_paired_base")
for arm in arms:
    rr=[g[arm] for g in pairs]
    print(arm,sum(r["tokens"] for r in rr),round(sum(r["ns"] for r in rr)*1e-9,4),
          round(rate(rr),3),round(100*(rate(rr)/base-1),2),
          *[sum(identity(g[arm])==identity(g[b]) for g in pairs) for b in ("plain","base")])
    for g in pairs:
        if identity(g[arm])!=identity(g["plain"]):
            print("difference from plain",arm,g[arm]["id"],g[arm]["phase"])
for a,b in [("groups","confidence"),("confidence","native")]:
    print(a,"vs",b,"different action histograms",sum(choices(g[a])!=choices(g[b]) for g in pairs),
          "of",len(pairs),"throughput delta %",round(100*(rate([g[a] for g in pairs])/rate([g[b] for g in pairs])-1),2))
print("native dflash vs ordinary ratio",round(base/rate([g["plain"] for g in pairs]),3))
for phase in ("forward","reverse"):
    print(phase,"rates",[round(rate([panel[q,phase][a] for q in ids]),2) for a in arms])
print("category, first turn, two measured requests per arm, tokens/s")
for q in ids:
    print(panel[q,"forward"]["base"]["category"],*[round(rate([panel[q,p][a] for p in ("forward","reverse")]),2) for a in arms])
