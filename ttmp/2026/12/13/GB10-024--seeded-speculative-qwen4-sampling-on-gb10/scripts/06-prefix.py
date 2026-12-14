#!/usr/bin/env python3
from pathlib import Path
import runpy,sys

here=Path(__file__).resolve().parent
src=here.parents[1]/"GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10"/"scripts"
parser=runpy.run_path(str(src/"03-analysis.py"))
read,common=parser["read"],parser["equal_prefix"]
greedy=read(src/"08-wide.txt")["baseline"]["plain"]["jsonl"]
sample=read(here/sys.argv[1])["baseline"]
a=sample["draft"]["structured"]
b=sample["plain"]["structured"]
assert a[0]==b[0]==greedy[0]
for u,v,x,y in [("df2","plain",a,b),("df2","greedy",a,greedy),("plain","greedy",b,greedy)]:
    k=common(x[1],y[1])
    print("PAIR",u,v,"prefix",k,"mismatches",sum(m!=n for m,n in zip(x[1],y[1])),"windows",x[1][k-8:k+8],y[1][k-8:k+8])
for k in [common(a[1],b[1]),0,1]:
    step=0x9E3779B97F4A7C15
    mask=(1<<64)-1
    seed=(7632647173703958409+step*k)&mask
    z=(seed+step)&mask
    z=((z^(z>>30))*0xBF58476D1CE4E5B9)&mask
    z=((z^(z>>27))*0x94D049BB133111EB)&mask
    z=z^(z>>31)
    print("offset",k,"seed",seed,"u",((z>>40)&0xFFFFFF)/(1<<24))
