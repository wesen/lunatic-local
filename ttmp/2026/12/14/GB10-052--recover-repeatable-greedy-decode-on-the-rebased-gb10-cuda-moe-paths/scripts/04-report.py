"""Collect all settings in both orders and check input lengths from the original release harness."""
import gzip,hashlib,runpy,sys,re
from pathlib import Path
from collections import defaultdict
s=Path(__file__).resolve().parent
read=runpy.run_path(str(next(s.parents[1].glob("GB10-050--*"))/"scripts/06-reduce.py"))
data=read['unpack'](sys.argv[1])
arms=defaultdict(list)
assert sys.argv[2:] in ([],["--hmma"])
order=["stock","hmma"] if len(sys.argv)==3 else ["stock","disabled","dense","routed","both"]
sections=data.split("\nORDER ")[1:]
assert len(sections)==2
for segment,run,want in zip(sections,["forward","reverse"],[order,order[::-1]]):
    tag,content=segment.split("\n",1)
    assert tag==run
    got=[]
    for part in ("\n"+content).split("\nPRECISION ")[1:]:
        mode,body=part.split("\n",1)
        got.append(mode)
        (score,pf),=re.findall(r"prefill-vs-step parity \(pp512\): (\d+)/16 exact \(pf ([\d.]+) t/s\)",body)
        arms[mode].append((int(score),float(pf),*read["direct"](body,4096)))
    assert got==want
for label,(a,b) in arms.items():
    print(label,"parity/16",a[0],b[0],"pp512,pp4096,tg128",a[1:],b[1:],"mean",*[(x+y)/2 for x,y in zip(a[1:],b[1:])])
