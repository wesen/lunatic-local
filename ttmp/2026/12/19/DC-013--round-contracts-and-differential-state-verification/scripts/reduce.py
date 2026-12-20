"""Report token equality and state deltas independently. Run beside handoff.txt and batch.txt."""
import json
from collections import Counter
from pathlib import Path

def read(file, kind):
    return [json.loads(line.split(" ",1)[1]) for line in Path(file).read_text().splitlines()
            if line.startswith(kind+" ")]

def changed(d):
    return bool(d["last_kv_changed_bytes"] or any(d[k]["changed"] for k in ("convolution","gdn_first_heads","ple")))

for file in ["handoff.txt","batch.txt"]:
    ref,=read(file,"REFERENCE")
    assert ref["version"]==1 and ref["state_version"]==1

live=read("handoff.txt","HANDOFF")
controls=read("handoff.txt","HANDOFF_CONTROL")
summary,=read("handoff.txt","HANDOFF_SUMMARY")
assert len(live)==summary["live_cases"] and not summary["smoke"]
print(summary)
print("width, sampled, entry", sorted(Counter((r["trace"]["width"],r["sampled"],r["entry"]) for r in live).items()))
assert all(len(r["live"])==len(r["fresh"])==8 and r["trace"]["retained_inputs"]==r["trace"]["produced"] for r in live)
for key in ("first_fresh_difference","first_split_difference","first_ordinary_difference"):
    print(key,dict(Counter(r[key] for r in live)))
print("live vs fresh physical differences",sum(map(changed,live)),"of",len(live))
for key in ("cold_vs_restored","cold_vs_split","split_vs_fresh"):
    print(key,"physical differences",sum(changed(c[key]) for c in controls),"of",len(controls))
print("poison trials and detected K bytes",Counter(r["corrupt_k_bytes_detected"] for r in live if r["entry"]=="poison"))
for r in read("batch.txt","BATCH_COMPARE"):
    print("ordered slots",r["generations"],r["slot"],"first unequal index",r["first_difference"])
    if r["first_difference"] is not None:
        for side in ["left","right"]:
            row=r[side]
            print(side, row["input"],row["position"],row["id"],row["reprojected_top2"])
print(read("batch.txt","BATCH_SUMMARY"))
