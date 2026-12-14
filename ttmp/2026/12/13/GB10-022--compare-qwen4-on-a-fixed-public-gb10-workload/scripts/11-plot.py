#!/usr/bin/env python3
"""Two full wall clocks, then each task group's fraction of observed local client time."""
from pathlib import Path
import runpy
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt

here=Path(__file__).resolve().parent
r=runpy.run_path(str(here/"11-budget.py"))
ink,local,paper,muted="#162D46","#006F72","#625395","#A6BFCC"
mpl.rcParams.update({"font.size":11,"axes.spines.right":False,"axes.spines.top":False,"axes.spines.left":False,
    "axes.spines.bottom":False,"text.color":ink,"xtick.color":ink,"ytick.color":ink,"axes.labelcolor":ink})
labels={"aime01":"AIME 1","aime15":"AIME 15","aime30":"AIME 30","code":"Code","story":"Story",
        "translation":"Translation","structured":"Structured"}
def draw(counts,times,elapsed,output):
    fig,(a,b)=plt.subplots(1,2,figsize=(12.2,5.9),gridspec_kw={"width_ratios":[1,1.15]})
    fig.subplots_adjust(top=.736,bottom=.22,left=.124,right=.972,wspace=.44)
    fig.text(.035,.914,"Qwen4 throughput depends on the workload",fontsize=20,weight="bold")
    fig.text(.035,.85,"One active request on one DGX Spark   •   Qwen4-35B-A3B with DFlash2   •   Client wall time after warmup",fontsize=11.7)
    for ax in (a,b):
        ax.grid(axis="x",alpha=.22)
        ax.set_axisbelow(True)
        ax.tick_params(length=0,pad=5)
    a.set_title("Full-wave decode intervals per second",loc="left",color=ink,weight="bold",pad=12,fontsize=12)
    a.set(xlim=(0,394),ylim=(3.9,-.56),xticks=[0,100,200,300],yticks=[.36,2.77],
          yticklabels=["JSONL\n1 request","Mixed\n75 requests"])
    for i,values in enumerate([(r["structured"](),8191/32.72),(sum(counts.values())/elapsed,723902/5046.15)]):
        y=i*2.41
        for j,(x,c) in enumerate(zip(values,(local,paper))):
            a.barh(y+j*.72,x,height=.6,color=c)
            a.text(x+5,y+j*.72,f"{x:.1f}",va="center",weight="bold",fontsize=11.2)
    a.text(0,-.18,"●  lunatic-local",color=local,weight="bold",transform=a.transAxes)
    a.text(.51,-.18,"●  NInfer, published",color=paper,weight="bold",transform=a.transAxes)
    b.set_title("Share of the local mixed run",loc="left",color=ink,weight="bold",pad=12,fontsize=12)
    order=sorted(times,key=times.get,reverse=True)
    b.set(xlim=(0,60),ylim=(6.62,-.61),xticks=[0,10,20,30,40,50],yticks=range(7),yticklabels=[labels[k] for k in order])
    for i,k in enumerate(order):
        x=100*times[k]/elapsed
        b.barh(i,x,height=.62,color=local if k in ("aime15","aime30") else muted)
        b.text(x+.85,i,f"{x:.1f}%",va="center",weight="bold",fontsize=10.8)
    b.text(0,-.18,"Elapsed seconds per group / total elapsed seconds",transform=b.transAxes,fontsize=10)
    fig.text(.035,.035,"JSONL uses a separate 8,192-token budget. The mixed run uses 15 prompts × 5 seeds. Weights, software and outputs differ.",fontsize=10.3)
    fig.savefig(output,dpi=144)
    plt.close(fig)

if __name__=="__main__":
    draw(*r["parse"](here/"10-corpus.txt")[:3],here/"gb10-022-workloads.png")
