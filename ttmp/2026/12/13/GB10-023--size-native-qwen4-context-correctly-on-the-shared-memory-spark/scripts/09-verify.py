#!/usr/bin/env python3
"""Check the observed estimator inputs and the advertised limit for each saved service."""
import hashlib
import json
import re
from pathlib import Path
p=Path(__file__).resolve().parent
d15=p.parents[1]/"GB10-015--qwen4-with-native-nvfp4-and-dflash2-on-gb10"/"scripts"
n=32768
reserve=1500000000
per=10660
old=64700416
new=old + 10*(4099-32)*128*4 + 248320 + 4
for rev,fixed in [("db46631",old),("4c71f2f",new)]:
    print(rev,"fixed",fixed,"threshold",reserve+fixed+per*n)
log=(p/"06-controls.txt").read_text().splitlines()
tests=[]
for line in log:
    if line.startswith("MODE "):
        name=line.split()[1]
    if not line.startswith("CONTROL "):continue
    sample=dict((k,int(v)) for k,v in re.findall(r"(\w+)=(\d+)",line))
    assert sample["simulated_free"]==reserve
    eff=sample["effective"]
    fit=((eff-reserve-old)//per)&~63 if eff>reserve+old else 2048
    cap=min(n,max(1024,fit))
    assert (fit,cap)==(sample["fit"],sample["cap"])
    print(name,eff,fit,cap)
    tests.append((name,cap))
assert tests==[("old",2048),("current",n),("bounded",2048)]

for src,limit,count in [(p/"07-q4.txt",n,19),(d15/"03-plain.txt",n,19),
                        (d15/"03-df2.txt",n,19),(p/"08-inkplain.txt",8192,8)]:
    lines=src.read_text().splitlines()
    [info]=[json.loads(s)["data"][0] for s in lines if s.startswith('{"data":')]
    assert info["max_model_len"]==limit
    replies=[json.loads(s[6:]) for s in lines if s.startswith("REPLY ")]
    assert len(replies)==count and all(r["finish"] in ("length","stop") for r in replies)
    answers=[(r["text"].strip(),r["finish"]) for r in replies if r["name"] in ("long","follow")]
    assert answers==[("485217","stop"),("712584","stop")]
    print(src.name,hashlib.sha256(src.read_bytes()).hexdigest(),info["id"],limit,len(replies),answers)
