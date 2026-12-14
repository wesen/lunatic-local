#!/usr/bin/env python3
"""Recheck the original reference IDs and per-stage digests. Run after collecting 03-05."""
import ast, csv, re
from pathlib import Path
def get(root):
    name=str(Path(__file__).parent/root)
    lines=Path(name+".txt").read_text()
    prompts=ast.literal_eval(re.search(r"Prompt IDs (.+)",lines)[1])
    vectors=[(ast.literal_eval(a),ast.literal_eval(b)) for a,b in re.findall(r"plain=(\[.*?\]) spec=(\[.*?\])",lines)]
    assert len(vectors)==5 and len(prompts)==45
    with open(name+".csv") as f:
        stages={(int(d["width"]),int(d["visit"]),d["tensor"]):d for d in csv.DictReader(f)}
    assert len(stages)==8*(48*6+1)
    return prompts,vectors,stages
prompt,original,ref=get("03-first")
for kind in ["03-first","04-attention","05-simt"]:
    ids,all_pairs,stages=get(kind)
    assert ids==prompt
    print(kind)
    print("cases (prompt, original length, new plain length, new speculative length, plain kept, spec vs original, pair agrees)")
    for i,((orig,_),(a,b)) in enumerate(zip(original,all_pairs)):
        print(i,len(orig),len(a),len(b),a==orig,b==orig,a==b)
        if kind=="05-simt": assert a==b==orig
    for w in sorted({k[0] for k in stages}):
        rows=[(i,k,r) for (width,i,k),r in stages.items() if width==w]
        n=sum(int(r["n"]) for i,k,r in rows)
        neq=sum(int(r["unequal"]) for i,k,r in rows)
        changed=sum(r["sha256"]!=ref[0,i,k]["sha256"] for i,k,r in rows)
        print("width",w,"unequal values within run",neq,"of",n,"changed tensors vs original plain",changed)
        if kind=="05-simt": assert neq==changed==0
