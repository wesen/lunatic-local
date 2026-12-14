#!/usr/bin/env python3
"""Compare loop cost to committed progress and check uniform route assumptions separately."""
from pathlib import Path
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt

d=Path(__file__).resolve().parent
ink,teal,violet,gray="#152F44","#006f68","#684973","#4A6376"
mpl.rcParams.update({"font.size":11,"axes.spines.right":False,"axes.spines.top":False,"axes.spines.left":False,
    "axes.spines.bottom":False,"text.color":ink,"xtick.color":ink,"ytick.color":ink,"axes.labelcolor":ink})
phases=[]
for line in (d/"01-budget.txt").read_text().splitlines():
    if not line.startswith("PHASE"):continue
    name,n,nt,rate,t,a,y,_,_=line[6:].rsplit(" ",8)
    phases.append((float(y),float(t),float(rate),name.replace("AIME26 #","AIME ")))
assert len(phases)==7
ys,ts,rs,labels=zip(*sorted(phases),strict=True)
fig,axes=plt.subplots(1,3,figsize=(12.3,5.4),sharey=True)
fig.subplots_adjust(left=.122,right=.98,bottom=.16,top=.735,wspace=.16)
fig.text(.028,.904,"What determines Qwen4 decode speed on one Spark?",fontsize=19,weight="bold")
fig.text(.028,.834,"NInfer  •  DFlash2  •  One active sequence  •  Per-request phase means, grouped by workload",fontsize=12)
for ax,values,title,unit,col in zip(axes,[ys,ts,rs],["Tokens per round","Milliseconds per round","Decode tokens per second"],
        [2,2,1],[teal,violet,ink],strict=True):
    ax.barh(range(len(labels)),values,height=.54,color=col)
    ax.set_title(title,loc="left",fontweight="bold",size=11.4,pad=8)
    ax.set_yticks(range(len(labels)),labels)
    ax.tick_params(length=0)
    ax.set_xlim(0,max(values)*1.26)
    ax.set_axisbelow(True)
    ax.grid(axis="x",alpha=.27)
    for j,value in enumerate(values):
        ax.text(value+.026*max(values),j,f"{value:.{unit}f}",va="center",color=col,size=10.7)
fig.text(.028,.034,"Source  •  NInfer 218171ca, single-Spark phase table. Means of per-request rates can differ from ratios of means.",color=gray,fontsize=10)
fig.savefig(d/"ninfer-decode.png",dpi=140,facecolor="white")
plt.close(fig)

widths=[]
for line in (d/"02-routes.txt").read_text().splitlines():
    if not line.startswith("WIDTH"):continue
    r=line.split()
    widths.append((int(r[1]),int(r[3]),float(r[7]),float(r[9])))
assert [x[0] for x in widths]==[4,8,12,16]
fig,ax=plt.subplots(figsize=(10.8,5.6))
fig.subplots_adjust(left=.097,right=.975,bottom=.218,top=.737)
fig.text(.032,.903,"How many experts does a block actually use?",fontsize=19,weight="bold")
fig.text(.032,.832,"Distinct experts per layer  •  256 experts available, eight routes per token",fontsize=12)
ax.set_axisbelow(True)
ax.grid(axis="y",alpha=.2)
ax.set_ylim(0,118)
ax.tick_params(length=0)
for i,(label,col) in enumerate([("Uniform model",violet),("Local route trace",teal)]):
    pos=[j+(-.17 if i==0 else .17) for j in range(4)]
    vals=[x[2+i] for x in widths]
    ax.bar(pos,vals,.31,color=col,label=label)
    for x,value in zip(pos,vals,strict=True):
        ax.text(x,value+2.5,f"{value:.2f}",ha="center",color=col,fontweight="bold")
ax.set_xticks(range(4),[f"Width {w}\n{n} round"+("s" if n!=1 else "") for w,n,_,_ in widths])
ax.legend(loc="upper left",frameon=False,ncol=2)
fig.text(.032,.065,"The formula is one feature of NInfer’s cost model. Observations come from lunatic-local’s GB10-028 traces.",color=gray,fontsize=10)
fig.text(.032,.027,"All 40 layers contribute. Width 12 has a single observation. Bars show expert counts per layer.",color=gray,fontsize=10)
fig.savefig(d/"ninfer-routes.png",dpi=140,facecolor="white")
