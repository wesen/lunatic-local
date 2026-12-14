#!/usr/bin/env python3
"""Chart the two separately measured response intervals for both models."""
from pathlib import Path
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from statistics import median

d=Path(__file__).resolve().parent
pairs={}
for line in (d/"05-summary.txt").read_text().splitlines():
    row=line.split()
    if row[0] in ("dense","moe"):
        model,job=row[:2]
    elif row[0] in ("a1","a2","b1","b2"):
        x=pairs.setdefault((model,job,row[0][0]),[])
        x.append((float(row[4]),float(row[5])))
ink,early,tail="#15293E","#006B70","#E0A646"
mpl.rcParams.update({"font.size":11, "axes.spines.right":False, "axes.spines.top":False,
    "axes.spines.left":False,"axes.spines.bottom":False,"text.color":ink,
    "axes.labelcolor":ink,"xtick.color":ink,"ytick.color":ink})
fig,axs=plt.subplots(1,2,figsize=(11.8,5.1))
fig.subplots_adjust(left=.16,right=.984,bottom=.268,top=.72,wspace=.17)
fig.text(.025,.911,"Reusing 6,144 prompt tokens on the second turn",fontweight="bold",fontsize=19)
fig.text(.025,.842,"Single-slot CUDA    •    GB10    •    8,192-token context    •    Two trials per version with orders reversed",fontsize=11)
for j,(model,name) in enumerate([("dense","Qwen3.5-4B"),("moe","Qwen3.6-35B-A3B")]):
    ax=axs[j]
    ax.set_title(name,loc="left",fontweight="bold")
    for i,(job,tree) in enumerate([("long","a"),("long","b"),("follow","a"),("follow","b")]):
        samples=pairs[model,job,tree]
        assert len(samples)==2
        early_ms,end_ms=[median(u) for u in zip(*samples)]
        ax.barh(3-i,early_ms,color=early,height=.58)
        ax.barh(3-i,end_ms-early_ms,left=early_ms,color=tail,height=.58)
        ax.text(end_ms+45,3-i,f"{end_ms:,.0f}",va="center",fontsize=11)
    ax.set_yticks([3,2,1,0],["First · original","First · revised","Follow-up · original","Follow-up · revised"] if j==0 else [])
    ax.set_xlim(0,2600)
    ax.set_xticks([0,500,1000,1500,2000])
    ax.set_xlabel("Median response time (ms)",labelpad=8)
    ax.tick_params(length=0,pad=6);ax.set_axisbelow(True)
    ax.grid(axis="x",alpha=.25)
fig.text(.025,.069,u"\u25A0",fontsize=15,color=early)
fig.text(.05,.073,"To first content or reasoning event")
fig.text(.425,.069,u"\u25A0",fontsize=15,color=tail)
fig.text(.45,.073,"From that event to the end of the stream")
fig.savefig(d/"gb10-021-conversation.png",dpi=120)
