"""Plot measured round costs and second-seed paired rates without transcribing timings."""
from pathlib import Path
import matplotlib as mpl
mpl.use("Agg")
import matplotlib.pyplot as plt
d = Path(__file__).resolve().parent
screen={}
for row in (d/"02-summary.txt").read_text().splitlines():
    cols=row.split()
    if cols and cols[0]=="ARM":
        screen[cols[1]]=dict(zip(cols[2::2],map(float,cols[3::2]),strict=True))
pairs={}
for row in (d/"04-short-summary.txt").read_text().splitlines():
    cols=row.split()
    if cols and cols[0]=="POOL":
        pairs[cols[1],cols[2]]=float(cols[3])
ink="#182e45"; teal="#00776a"; gold="#ae4d12"; muted="#516579"; edge="#bed1d8"
mpl.rcParams.update({"font.family":"DejaVu Sans","font.size":10.5,"axes.spines.top":False,"axes.spines.left":False,
    "axes.spines.right":False,"axes.spines.bottom":False,"text.color":ink,
    "xtick.color":muted,"ytick.color":ink,"axes.labelcolor":ink})
fig,(a,b)=plt.subplots(1,2,figsize=(12,5.4))
fig.subplots_adjust(left=.12,right=.95,top=.71,bottom=.225,wspace=.5)
fig.text(.034,.915,"Changing the draft vocabulary in Qwen4",size=20,weight="bold")
fig.text(.035,.849,"DGX Spark    /    one sequence    /    15 tasks    /    same target model and sampling policy",size=11.6)
a.set_title("Time in verification by policy",loc="left",size=13,weight="bold",pad=16,color=ink)
b.set_title("Throughput on the second seed",loc="left",size=13,weight="bold",pad=16,color=ink)
for ax in a,b:
    ax.grid(axis="x",color="#dde5eb",lw=.8)
    ax.tick_params(length=0,pad=6)
    ax.set_axisbelow(True)
for y,k in enumerate(("full","combined","large","feedback","fill")):
    sec=screen[k]["verify_s"]
    a.barh(y,sec,color=teal if k=="combined" else gold if k=="full" else muted,height=.49)
    a.text(sec+1.4,y,f"{sec:.2f}",va="center",size=10.5)
a.set_xlim(0,90)
a.set_yticks(range(5),["Full","Both changes","Larger set","Feedback","Control"])
a.set_xlabel("Seconds across 15 × 512 generated tokens",labelpad=10)
for y,k in enumerate(("overall","translation","structured","story","code","aime")):
    x=[pairs[m,k] for m in ("fill","adapt")]
    b.plot(x,[y,y],color=edge,lw=3,zorder=1)
    b.scatter(x,[y,y],color=[muted,teal],s=60,zorder=2)
    b.text(x[0]-3,y,f"{x[0]:.1f}",va="center",ha="right",size=10,color=muted)
    b.text(x[1]+3,y,f"{x[1]:.1f}",va="center",ha="left",size=10,color=teal,weight="bold")
b.set_yticks(range(6),["Pooled","Translation","Structured","Story","Code","AIME"])
b.axhline(.5,lw=1,color=edge)
b.set_xlim(36,194)
b.set_ylim(-.5,5.5)
b.set_xlabel("Intervals per wall second, up to 1,024 tokens",labelpad=10)
fig.text(.035,.045,"Development run at left. Release runs at right use the 40,960-row control (gray) and 61,440 rows with feedback (green).",size=10.3,color=muted)
fig.savefig(d/"gb10-033-vocabulary.png",dpi=160)
