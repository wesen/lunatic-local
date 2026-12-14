"""Post hoc. Separate reasoning from assistant text in each pair of greedy continuations."""
from collections import Counter
from itertools import combinations
from pathlib import Path
import runpy,sys,statistics
m=runpy.run_path(str(Path(__file__).with_name("02-score.py")))
controls={200001,200008,200010,200004,200006}
def separate(r):
    y=r["ids"]
    layout=tuple(q for q in y if q in controls)
    assert layout==(200001,200008,200010,200001,200004,200010,200006),layout
    i=y.index(200004)
    return y[2:i-2],y[i+1:-2]
data={}
for path in map(Path,sys.argv[1:]):
    d=m["read"](path)
    name=path.name.split(".")[0]
    data[name]={k:separate(r) for k,r in d.items()}
    print("TOKENS",name,"thinking",sum(len(r) for r,a in data[name].values()),
          "text",sum(len(a) for r,a in data[name].values()),"control",len(d)*7)
for x,y in combinations(data,2):
    divergences=[]
    counts=Counter()
    for k,(r,a) in data[x].items():
        s,b=data[y][k]
        counts["text_equal"]+=int(a==b)
        counts["thinking_equal"]+=int(r==s)
        if r!=s:
            divergences.append(next((i for i,(u,v) in enumerate(zip(r,s)) if u!=v),min(len(r),len(s))))
    positions=(min(divergences),statistics.median(divergences),max(divergences)) if divergences else ()
    print("IDS",x,y,dict(counts),"thinking_equal_prefix_range_median",positions)
