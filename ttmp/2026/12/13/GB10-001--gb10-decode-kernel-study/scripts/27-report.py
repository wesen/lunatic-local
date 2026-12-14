"""Recompute the project report's figures from E05, E11 and E13–14. No network or GPU."""
from pathlib import Path
import re
from statistics import median

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.ticker import StrMethodFormatter

root = Path(__file__).resolve().parent
def data(i):
    return (root / f"{i:02d}-results.txt").read_text()

def stream(i):
    return re.findall(r"^[012] (code|prose|math) (\S+) 160 (\S+) \w+ 160$", data(i), re.M)

def counters(line):
    def number(key):
        return int(re.search(key + r"=(\d+)", line)[1])
    def vector(key, cast):
        return list(map(cast, re.search(key + r"=\[([^]]+)\]", line)[1].split(", ")))
    out, rounds, drafted, accepted = map(number, ("out", "rounds", "drafted", "accepted"))
    tail = out - 1 - rounds - accepted
    hist = vector("w_hist", int)
    costs = vector("costs", float)
    assert len(costs) == len(hist) == 16 and sum(hist) == rounds
    assert sum(i * n for i, n in enumerate(hist)) == drafted and tail in (0, 1)
    expected = sum(n * c for n,c in zip(hist,costs))
    observed = float(re.search(r"v_ms=([\d.]+)",line)[1])
    return rounds, drafted, accepted, tail, expected, observed

names = ["code", "prose", "math"]
plain, draft = stream(25), stream(23)
assert [row[0] for row in draft] == [row[0] for row in plain] == names * 3
# One unmeasured warm-up request, then the measured cases in client order.
lines = [ln for ln in data(23).splitlines() if ln.startswith("[spec] out=160 ")]
assert len(lines) == 1 + len(draft)
entries = [counters(ln) for ln in lines[1:]]
cli, = [counters(ln) for ln in data(23).splitlines() if ln.startswith("[spec] out=128 ")]
print("case rounds draft accepted tail startup_sum_ms v_ms v_ms/round excess_pct")
for i, name in enumerate(names + ["CLI"]):
    runs = entries[i::3] if i < 3 else [cli]
    r,d,a,t,e = runs[0][:-1]
    assert all(x[:-1] == (r,d,a,t,e) for x in runs)
    v = median(x[-1] for x in runs)
    print(name,r,d,a,t,f"{e:.6f}",v,f"{v/r:.4f}",f"{100*(v/e-1):.4f}")
    print("  v_ms", [x[-1] for x in runs])
    if i < 3:
        print("  rates + TTFT, plain then draft", [tuple(median(float(x[k]) for x in rows[i::3])
              for k in (1,2)) for rows in (plain, draft)])
print("Comparison includes plain tail in v_ms if present. Startup sum excludes tail.")

ink, grey, teal, orange = "#182e44", "#476075", "#00766c", "#bd521c"
plt.rcParams.update({"font.size":12, "text.color":ink, "axes.labelcolor":grey,
                     "xtick.color":grey, "ytick.color":ink, "font.family":"DejaVu Sans"})
def figure(title, subtitle):
    fig, ax = plt.subplots(figsize=(10.8,5.2))
    fig.subplots_adjust(left=.15, bottom=.20, top=.76, right=.95)
    fig.text(.045,.89,title,weight="bold",fontsize=18)
    fig.text(.045,.82,subtitle,color=grey,fontsize=12)
    for spine in ax.spines.values():
        spine.set_visible(False)
    ax.tick_params(length=0,pad=8)
    ax.set_axisbelow(True)
    return fig, ax

fig, ax = figure("How fast did the three answers arrive?",
    "Inkling-2-Mini on GB10   /   Single stream   /   160 tokens per request")
for i,name in enumerate(names):
    for rows, y, color in [(plain,i+.14,grey), (draft,i-.14,teal)]:
        rates = [float(row[1]) for row in rows[i::3]]
        value = median(rates)
        ax.barh(y,value,.235,color=color)
        ax.text(value+1,y,f"{value:.2f}",va="center",color=color,weight="bold")
ax.set(xlim=(0,100), yticks=[0,1,2], yticklabels=["Code","Prose","Math"])
ax.invert_yaxis()
ax.grid(axis="x",color="#e1e7ec")
fig.text(.048,.05,"Plain",weight="bold",color=grey)
fig.text(.123,.05,"DSpark",weight="bold",color=teal)
fig.text(.23,.05,"Median tokens/s over three repeats. Output differed between modes.",fontsize=11)
fig.savefig(root/"gb10-inkling-rounds.png",dpi=160)
plt.close(fig)

# E05 uses the first 32 cells, as in 26-audit.py.
points = [tuple(map(float,m)) for m in re.findall(
    r"batches=(\d+) .*?v=0 bit_equal=1 .*?median=([\d.]+)","\n".join(data(7).splitlines()[1:33]))]
assert [p[0] for p in points] == [8,16,32,64]
fig, ax = figure("64 routes at three levels of expert reuse",
    "Eight input positions, eight experts each   /   NVFP4 projections and intermediate quantization")
for i,(groups,us) in enumerate(points[1:]):
    ax.barh(i,us,.47,color=orange)
    ax.text(us+15,i,f"{us:,.2f} µs",va="center",weight="bold")
ax.set(xlim=(0,1550), xticks=[0,300,600,900,1200,1500],yticks=[0,1,2],
       yticklabels=["16 groups","32 groups","64 groups"])
ax.xaxis.set_major_formatter(StrMethodFormatter("{x:,.0f}"))
ax.invert_yaxis()
ax.grid(axis="x",color="#e1e7ec")
fig.text(.046,.05,"GB10   /   Stock kernels   /   Synthetic routing   /   Median elapsed time per launch sequence",fontsize=11)
fig.savefig(root/"gb10-inkling-groups.png",dpi=160)
plt.close(fig)

visits, descriptors, second, pairs = map(int,re.search(r"^total (\d+) (\d+) (\d+) (\d+)$", data(20), re.M).groups())
control = 127*44*8
assert pairs == (26+175+1)*44*8 and visits == (26+1)*44
print("routing: M=1 groups, pairs per descriptor, descriptor reduction %, second %")
print(control, pairs/descriptors, 100*(1-descriptors/control), 100*second/descriptors)
