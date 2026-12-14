#!/usr/bin/env python3
"""Use paired direct medians and paired production whole-wave data with independent axes."""
from pathlib import Path
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
from statistics import median
p=Path(__file__).resolve().parent
pairs={}
for line in (p/"05-summary.txt").read_text().splitlines():
    row=line.split()
    if "paired_pct" in row:
        pairs[row[0]]=list(map(float,row[-2:]))
service=[float(r.split()[5]) for r in (p/"06-summary.txt").read_text().splitlines() if r.startswith("RUN ")]
assert len(service)==4
ink,old,new,ext="#15293E","#895219","#006B70","#5B4C96"
mpl.rcParams.update({"font.size":11,"axes.spines.right":False,"axes.spines.top":False,"axes.spines.left":False,
    "axes.spines.bottom":False,"text.color":ink,"xtick.color":ink,"ytick.color":ink,"axes.labelcolor":ink})
fig,(a,b)=plt.subplots(1,2,figsize=(11.9,5.68),gridspec_kw=dict(width_ratios=[1.2,1]))
fig.subplots_adjust(left=.107,right=.974,bottom=.238,top=.737,wspace=.6)
fig.text(.035,.918,"A large gain on the calibrated JSONL fixture",fontweight="bold",fontsize=19)
fig.text(.035,.854,"Qwen4-35B-A3B with DFlash2 on one GB10    •    One active request    •    All paired local outputs matched",fontsize=11.3)
for ax in [a,b]:
    ax.tick_params(length=0,pad=6)
    ax.grid(axis="x",alpha=.25)
    ax.set_axisbelow(True)
labels={"structured":"JSONL","events":"Events","columns":"Table","prose":"Prose","code":"Code","csv":"CSV","sql":"SQL"}
for i,k in enumerate(labels):
    x,y=pairs[k]
    a.plot([x,y],[i,i],color=ink,alpha=.6,zorder=2)
    a.scatter([x],[i],s=52,c=[old],zorder=3)
    a.scatter([y],[i],s=42,marker='x',c=[new],zorder=4)
a.axvline(0,color=ink,lw=.9,alpha=.5)
a.set(yticks=range(7),yticklabels=labels.values(),xticks=[0,10,20,30,40],xlim=(-4,44),ylim=(6.55,-.55),xlabel="Change in direct decode rate (%)")
a.set_title("Two orders for each prompt",color=ink,fontsize=13,weight="bold",loc="left",pad=12)
vals=[median([service[0],service[3]]),8191/32.72,median(service[1:3])]
b.set_title("Release HTTP, full JSONL wave",color=ink,fontsize=13,weight="bold",loc="left",pad=12)
b.barh([2,1,0],vals,color=[old,ext,new],height=.56)
b.set(yticks=[2,1,0],yticklabels=["Prior build","NInfer¹","Predictor"],xlim=(0,352),xticks=[0,100,200,300],xlabel="Decode tokens per second")
for y,val in zip([2,1,0],vals):
    b.text(val-10,y,f"{val:.2f}",va="center",ha="right",color="white",weight="bold")
fig.text(.035,.086,"●   A1 → B1",color=old,weight="bold")
fig.text(.158,.086,"×   A2 → B2",color=new,weight="bold")
fig.text(.304,.086,"¹ Published 8,191 decode tokens / 32.72 s. Different model packing, draft head and driver.",fontsize=10)
fig.text(.035,.027,"GB10-030     •     Left uses up to 2,304 output IDs. Right uses the 8,192-token cap. Neither local build delivered all 160 requested records.",fontsize=9.3)
fig.savefig(p/"gb10-030-periodic.png",dpi=135)
