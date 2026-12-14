#!/usr/bin/env python3
"""Produce the article figure directly from the final kernel screen and ABBA reduction."""
from pathlib import Path
import numpy as np
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
p=Path(__file__).resolve().parent
raw={}
for line in (p/"03-unroll.txt").read_text().splitlines():
    if not line.startswith("ATTN "): continue
    f=line.split()
    if f[2] in ("base","v16x2u4"):
        raw[int(f[1]),f[2]]=float(f[16])
times=[float(line.split()[5]) for line in (p/"06-summary.txt").read_text().splitlines() if line.startswith("RUN ")]
assert len(times)==4 and len(raw)==12
ink,old,new="#15293E","#86501A","#006B70"
mpl.rcParams.update({"font.size":11,"axes.spines.right":False,"axes.spines.top":False,
                   "axes.spines.left":False,"axes.spines.bottom":False,
                   "text.color":ink,"xtick.color":ink,"ytick.color":ink,"axes.labelcolor":ink})
fig,(a,b)=plt.subplots(1,2,figsize=(11.25,5.45),gridspec_kw=dict(width_ratios=[1.47,1]))
fig.subplots_adjust(left=.08,right=.98,bottom=.24,top=.72,wspace=.32)
fig.text(.04,.92,"Qwen4 DFlash2 on a single DGX Spark",fontweight="bold",fontsize=19)
fig.text(.04,.853,"The draft window fills at 2,048 keys. End-to-end performance includes the entire target and host.",fontsize=12)
for ax in [a,b]:
    ax.tick_params(length=0,pad=7)
    ax.grid(axis="y",alpha=.26)
    ax.set_axisbelow(True)
x=[0,150,1024,2048]
for k,c in [("base",old),("v16x2u4",new)]:
    y=[raw[i,k] for i in x]
    a.plot(x,y,color=c,marker="o",linewidth=2.6,markersize=6)
    a.annotate(f"{y[-1]:.1f} µs",(2048,y[-1]),xytext=(0,11),textcoords="offset points",color=c,ha="right",weight="bold")
a.set(xlim=(-40,2090),ylim=(0,805),xticks=[0,512,1024,1536,2048],yticks=np.arange(0,801,200),xlabel="Tokens before the draft block")
a.set_title("Time per attention call (µs)",loc="left",fontsize=13,weight="bold",color=ink,pad=12)
b.set_title("HTTP decode tokens per second",loc="left",fontsize=13,weight="bold",color=ink,pad=12)
b.bar(list(range(4)),times,width=.68,color=[old,new,new,old])
for i,v in enumerate(times):
    b.text(i,v+7,f"{v:.1f}",ha="center",weight="bold",fontsize=10)
b.set(ylim=(0,265),yticks=range(0,251,50),xticks=range(4),xticklabels=["A1","B1","B2","A2"],xlabel="Run order")
fig.text(.04,.085,"A   Original",color=old,weight="bold")
fig.text(.175,.085,"B   Parallel",color=new,weight="bold")
fig.text(.31,.085,"The B server also includes the candidate-selection refinement. Each answer had 8,192 tokens.",fontsize=10)
fig.text(.04,.025,"GB10-029    •    Left uses CUDA event medians on repeated arrays. Right uses four cold services after one warm-up each.",fontsize=9)
fig.savefig(p/"gb10-029-draft-window.png",dpi=165)
