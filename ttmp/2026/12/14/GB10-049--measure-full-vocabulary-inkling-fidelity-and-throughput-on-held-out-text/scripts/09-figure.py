"""Regenerate the comparison from full-vocabulary reductions and the two release timing panels."""
from pathlib import Path
from statistics import harmonic_mean
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
here=Path(__file__).resolve().parent
kl={}
for line in (here/"07-summary.txt").read_text().splitlines():
    v=line.split()
    if v[:2]==["SCORE","ref-bf"]:kl[v[2],v[3]]=float(v[8])
steps={}
for p in ("05-summary.txt","08-summary.txt"):
    for line in (here/p).read_text().splitlines():
        f=line.split()
        if f[:2]==["steps","all"]:
            assert f[3]=="pooled_tps"
            steps.setdefault(int(f[2]),[]).append(float(f[4]))
assert list(map(len,[steps[m] for m in (15,14,12,0)]))==[2,1,1,2]
ink="#182e45";teal="#007972";gold="#ac530e";blue="#406bb0"
mpl.rcParams.update({"font.size":10.7,"font.family":"DejaVu Sans","axes.spines.right":False,
    "axes.spines.top":False,"axes.spines.bottom":False,"axes.spines.left":False,
    "axes.labelcolor":ink,"ytick.color":ink,"xtick.color":ink,"text.color":ink})
fig,(a,b)=plt.subplots(1,2,figsize=(11.5,5.2),gridspec_kw={"width_ratios":[1.22,1]})
fig.subplots_adjust(left=.104,right=.965,top=.70,bottom=.225,wspace=.40)
fig.text(.04,.915,"Inkling-2-Mini on one DGX Spark",fontsize=19,weight="bold")
fig.text(.04,.85,"The arithmetic reference uses BF16 at tensor boundaries. All backends receive the same 768 histories.",fontsize=11.5)
a.set_title("Mean KL divergence by source (nats)",loc="left",fontsize=12.3,pad=16,color=ink,weight="bold")
b.set_title("Native single-token steps per second",loc="left",fontsize=12.3,pad=16,color=ink,weight="bold")
for ax in a,b:
    ax.set_axisbelow(True);ax.grid(axis="x",alpha=.22);ax.tick_params(length=0,pad=5)
for j,(label,key,color) in enumerate([("vLLM last","last",gold),("Native 12","clipped12",blue),("Native 15","clipped15",teal)]):
    xx=[kl[x,key] for x in ("prose","code","tool")]
    a.barh([i+(j-1)*.235 for i in [2,1,0]],xx,height=.204,color=color,label=label)
a.set(yticks=[2,1,0],yticklabels=["Prose","Rust","Tool JSONL"],xlim=(0,.034),xticks=[0,.01,.02,.03])
a.legend(frameon=False,ncol=3,loc="upper left",bbox_to_anchor=(-.18,-.13),fontsize=10,handlelength=1,columnspacing=1)
for j,m in enumerate([15,14,12,0]):
    x=harmonic_mean(steps[m])
    b.barh(3-j,x,height=.61,color=[teal,ink,blue,ink][j])
    b.text(x+.6,3-j,f"{x:.2f}",va="center",weight="bold")
b.set(yticks=[3,2,1,0],yticklabels=["Mask 15","Mask 14","Mask 12","Mask 0"],xticks=[0,10,20,30,40,50],xlim=(0,54))
fig.text(.554,.085,"Equal work per timing panel. Masks 15 and 0 ran twice.",fontsize=10)
fig.savefig(here/"gb10-049-precision.png",dpi=170)
