"""Validate paired trials, then pool delivered tokens, gaps and measured service time."""
from collections import Counter, defaultdict
import json, math, sys
from pathlib import Path

lines = Path(sys.argv[1]).read_text().splitlines()
records = [json.loads(line[6:]) for line in lines if line.startswith("TRIAL ")]
arms = ['plain','native','compiled','four','eight','twelve','sixteen','confidence','distinct','groups']
names = ['code','records','prose']
groups = defaultdict(list)
refs = {}
for r in records:
    name,arm = r['name'],r['arm']
    ref = refs.setdefault(name,r['tokens'])
    assert r['equal']==(ref==r['tokens']), (name,arm)
    if not r['equal']:
        off = next((i for i,(x,y) in enumerate(zip(ref,r['tokens'])) if x!=y),min(len(ref),len(r['tokens'])))
        print("MISMATCH",name,arm,off)
    t=r['at_ns']
    assert len(t)==len(r['tokens']) and t==sorted(t) and t[-1]<=r['ns']
    assert len(t)-r['delivered'] in (0,1)
    if not r.get("warm",False):
        groups[name,r['reverse']].append(r)

pilot = "warm" not in records[0]
assert len(records)==len(arms)*((1+2*len(names)) if pilot else 3*len(names))
for name in names:
    for reverse in [False,True]:
        group = groups[name,reverse]
        assert [r['arm'] for r in group] == (arms[::-1] if reverse else arms)
        decisions={r['arm']:r['widths'] for r in group}
        if decisions['native']!=decisions['compiled']:
            print('BASELINE WIDTH MISMATCH',name,reverse,len(decisions['native']),len(decisions['compiled']))
            assert pilot
        if not pilot:
            assert decisions['native']==next(r['widths'] for r in groups[name,False] if r['arm']=='native')

def stats(rows):
    n=sum(r['delivered'] for r in rows)
    costs=sum(r['ns'] for r in rows)
    widths=Counter(w for r in rows for w in r['widths'])
    control=sum(r['control_ns'] for r in rows)/max(1,widths.total())
    gaps=[]
    for r in rows:
        t=r['at_ns'][:r['delivered']]
        gaps.extend(b-a for a,b in zip(t,t[1:]))
    p95=sorted(gaps)[math.ceil(.95*len(gaps))-1]/1e6
    return n,1e9*n/costs,p95,control,dict(sorted(widths.items()))

print('requests',len(records),'matched',sum(r['equal'] for r in records))
for name in ['all',*names]:
    print(name,'arm delivered tok/s delta% p95_ms host_ns_per_round widths')
    rows={a:[r for r in records if not r.get('warm',False) and r['arm']==a and r['name'] in (names if name=='all' else [name])] for a in arms}
    baseline=stats(rows['native'])[1]
    for arm in arms:
        n,t,p,c,w=stats(rows[arm])
        print(arm,n,round(t,3),round(100*(t/baseline-1),2),round(p,3),round(c),w)
for arm in ['compiled','confidence','distinct','groups']:
    print(arm,'paired gains %', [round(100*(group[0]['ns']/group[1]['ns']-1),2)
        for name in names for rev in [False,True]
        for group in [[next(r for r in groups[name,rev] if r['arm']==a) for a in ('native',arm)]]])
assert all(r['equal'] for r in records)
for name in names:
    for rev in [False,True]:
        w={r['arm']:r['widths'] for r in groups[name,rev]}
        print('same schedule',name,rev,'distinct=groups',w['distinct']==w['groups'],'distinct=confidence',w['distinct']==w['confidence'])
