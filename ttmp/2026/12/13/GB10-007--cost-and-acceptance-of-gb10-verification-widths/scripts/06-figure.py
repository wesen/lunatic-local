#!/usr/bin/env python3
"""Display every measured duration plus the nonoverlapping partition by width."""
import gzip, json, runpy
from collections import defaultdict
from pathlib import Path
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib import __version__
here=Path(__file__).resolve().parent
account=runpy.run_path(str(here/'02-nodes.py'))["account"]
graphs=json.loads(gzip.decompress((here/'01-nodes.json.gz').read_bytes()))
data=defaultdict(list)
for g in graphs:
    _,parts,_=account(g)
    data[g["width"]].append((g["span_ns"]/1e6,parts["experts"]/1e6))
assert len(graphs)==113
f=Figure(figsize=(10,5.7),facecolor='white',dpi=170)
a=f.add_axes([0.08,0.17,0.89,0.64])
left='#19394a'
mid='#007c82'
light='#e3a06e'
f.text(.08,.92,"GPU time per verification round on GB10",fontsize=19,weight='bold',color=left)
f.text(.08,.853,"Inkling-2-Mini with Inco DFlash2    /    113 CUDA graph replays    /    full draft vocabulary",fontsize=11,color=left)
a.set_ylim(0,80)
a.set_xlim(1.37,16.65)
a.set_xticks(sorted(data),[f"{w}\n(n={len(data[w])})" for w in sorted(data)])
a.set_xlabel("Target rows verified in the round",labelpad=8,color=left,fontsize=11)
a.set_ylabel("GPU time (ms)",color=left,fontsize=11)
a.tick_params(axis='both',length=0,pad=6,colors=left)
for axis in a.spines.values():
    axis.set_visible(False)
a.set_axisbelow(True)
a.grid(axis='y',color='#d6e0e5',linewidth=.7)
handles=[]
for idx,(name,c,marker) in enumerate([("Whole graph",left,"o"),("Routed expert projections",mid,"s"),("Remaining time","#a75427","^")]):
    handles.append(Line2D([0],[0],linestyle="none",color=c,marker=marker,label=name))
    for w,r in data.items():
        # Deterministic displacement along x separates events at the same width.
        vals=[(t,e,t-e)[idx] for t,e in r]
        xs=[w+.42*((j+.5)/len(r)-.5) for j in range(len(r))]
        a.scatter(xs,vals,color=c,alpha=.75,s=18,marker=marker,linewidths=0)
        avg=sum(vals)/len(vals)
        if len(r)>1:
            a.plot([w-.29,w+.29],[avg,avg],lw=2.1,color=c)
a.legend(handles=handles,frameon=False,loc="upper left",labelcolor=left,fontsize=10,handletextpad=.35)
dst=here/"gb10-007-rounds.png"
f.savefig(dst)
print(__version__,dst.name,len(graphs),len(data))
