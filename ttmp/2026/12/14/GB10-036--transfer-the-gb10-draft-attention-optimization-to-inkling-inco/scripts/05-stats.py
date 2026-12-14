#!/usr/bin/env python3
"""Reduce paired ratios using the two directions equally. Preserve block-level variability."""
import re,math,statistics as st,sys,gzip
from pathlib import Path
def read(p):
    return (gzip.decompress(p.read_bytes()) if p.suffix==".gz" else p.read_bytes()).decode()
def observations(text):
    arms=re.findall(r"^DIRECT (pair|serial)(?: --draft .* --iters 128)?$",text,re.M)
    rates=list(map(float,re.findall(r"\(bs=8, 128 tok, prompt=39 tok\): decode = ([\d.]+) tok/s",text)))
    elapsed=re.findall(r"^  accept = (\d+)/(\d+) .*?(\d+) rounds\) \| verify=([\d.]+)ms draft=([\d.]+)ms prefill=([\d.]+)ms",text,re.M)
    assert len(arms)==len(rates)==len(elapsed)
    return list(zip(arms,rates,elapsed,strict=True))
def report(obs):
    exact=[a for a in obs if a[0]=="serial"]
    pair=[a for a in obs if a[0]=="pair"]
    assert len(exact)==len(pair)
    for p in obs:print("ROW",p[0],p[1],*p[2])
    for z in (exact,pair):
        print("MEAN_MEDIAN",z[0][0],st.mean(x[1] for x in z),st.median(x[1] for x in z))
    ratios=[]
    for a,b in zip(obs[::2],obs[1::2],strict=True):
        x,y=sorted([a,b],key=lambda x:x[0])
        assert x[0]=="pair" and y[0]=="serial"
        ratios.append(x[1]/y[1])
    print("RATIOS",ratios)
    print("PAIRED geometric_pct",100*(st.geometric_mean(ratios)-1),"sd_pct",100*st.stdev(ratios),
          "pairs",len(ratios),"range",min(ratios),max(ratios))
    print("BALANCED_BLOCK_GEOM_PCT",[100*(math.sqrt(a*b)-1) for a,b in zip(ratios[::2],ratios[1::2],strict=True)])
    return ratios
prior=observations(read(Path(sys.argv[1])))
assert len(prior)==4
ratios=report(prior)
print("CONTROL prior two-ratio sd and observed effect",st.stdev(ratios),1-st.geometric_mean(ratios))
if len(sys.argv)>2:
    trial=observations(read(Path(sys.argv[2])))
    assert "".join("A" if p[0]=="serial" else "B" for p in trial)=="ABBABAABBAABABBA"
    print("NEW")
    report(trial)
    print("POOLED")
    report(prior+trial)
