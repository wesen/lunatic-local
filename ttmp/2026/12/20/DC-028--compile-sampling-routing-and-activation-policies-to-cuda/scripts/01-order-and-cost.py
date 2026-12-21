"""Small counterexample for fusion order and a logical traffic estimate."""
import itertools
import json
from pathlib import Path

def transform(x):
    return min(2., max(-2., x*.5))

def winner(xs):
    return max(range(len(xs)), key=xs.__getitem__)

# All inputs and arithmetic results are exactly representable in f32.
diffs = []
for a,b in itertools.product([-6.,1.,3.,8.], repeat=2):
    correct = [transform(a)+1., transform(b)]
    moved = [transform(a+1.), transform(b)]
    if winner(correct) != winner(moved):
        diffs.append((a,b,correct,moved))
print("winner changes",len(diffs),"of 16", "first", diffs[0])
root = Path(__file__).resolve().parents[5]
log=next(root.glob("2026/12/20/DC-024*/scripts/graph.jsonl"))
for label in ("switch0", "switch3"):
    r=next(r for r in map(json.loads,log.read_text().splitlines()) if r["label"]==label)
    n=r["execution"]["logit_map"]["rows"]
    print(label, "rows",n,"FP32 logical map bytes",n*248320*8)
print("grammar bitset bytes at width four",4*((248320+31)//32)*4)
