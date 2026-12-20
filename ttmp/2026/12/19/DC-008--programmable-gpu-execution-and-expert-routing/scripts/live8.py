import json,subprocess,urllib.request,time,hashlib
from statistics import median
def ctl(*args):
    raw=subprocess.check_output(["./lunatic-local","programs","--socket",socket,*args])
    return json.loads(raw)
def request(limit=64,temp=0.0,prompt="Write a Python function for a stable priority queue and provide tests."):
    payload=dict(model="q4",messages=[dict(role="user",content=prompt)],
                 temperature=temp,seed=42,max_tokens=limit,reasoning_effort="none")
    req=urllib.request.Request("http://127.0.0.1:18764/v1/chat/completions",
        json.dumps(payload).encode(),{"Content-Type":"application/json"})
    start=time.perf_counter()
    res=json.load(urllib.request.urlopen(req,timeout=120))
    dt=time.perf_counter()-start
    msg=json.dumps(res["choices"][0]["message"],sort_keys=True)
    return hashlib.sha256(msg.encode()).hexdigest()[:16],res["usage"]["completion_tokens"],round(dt*1000,2)

import sys
socket="private/operator"+(sys.argv[1] if len(sys.argv)>1 else "8")+".sock"
def load(name,fixture,replace=False):
    return ctl("replace" if replace else "attach",name,"dc-"+fixture+".json")
def detach(name):
    ctl("detach",name)
def page(name):
    out=[]
    while True:
        p=ctl("drain",name)
        assert not p["lost"],p["lost"]
        out.extend(e["values"] for e in p["events"])
        if len(p["events"])<32:return out
def panel(name,ref=None):
    warm=request()
    runs=[request() for _ in range(3)]
    print(name,warm,runs,"median",median(x[2] for x in runs))
    assert all(x[:2]==warm[:2] for x in runs)
    if ref:assert ref==warm[:2]
    return warm[:2]
ref=panel("off")
load("count","expert-count")
panel("count",ref)
counts=ctl("inspect","count")
print(counts)
assert counts["counts"]["errors"]["0"]==0
load("count","expert-flood",True)
panel("stream",ref)
stats=ctl("inspect","count")
print(stats)
assert stats["lost"]+stats["queued"]==stats["calls"] and stats["lost"]>0
detach("count")
load("routes","experts")
load("pf","prefill")
long_prompt="Explain these lines. "+"hello world "*50
def probe(name,prompt,limit=1):
    m=request(limit,0,prompt)
    pre=page("pf")[0]
    events=page("routes")
    if not events:
        print(name,m,pre,"no new rows")
        assert pre[0]==pre[1] and limit==1
        return m[:2],pre
    ids,hits,groups,rows,split,revision,errors=zip(*events)
    rows=rows[0]
    expert0=dict(zip(ids,hits)).get(0,0)
    print(name,m,pre,"rows",rows,"split",split[0],"hits",sum(hits),"groups",sum(groups),"distinct",len(ids),"expert0",expert0,"revision",revision[0],"errors",max(errors))
    assert not max(errors) and sum(hits)==8*rows
    assert all((h+7)//8<=g<=h for h,g in zip(hits,groups))
    if limit==1:
        assert rows==pre[0]-pre[1] and sum(groups)==sum((h+7)//8 for h in hits)
    if name.startswith("biased"):assert expert0==rows
    return m[:2],pre
baseline,pre=probe("base-long",long_prompt)
assert pre[0]>64
small="Print the first five Fibonacci numbers."
base_small,_=probe("base-small",small,32)
load("target","zero")
zero,pre=probe("zero-small",small,32)
assert zero==base_small and pre[1]==0
load("target","router",True)
biased,pre=probe("biased-small",small,32)
assert pre[1]==0
again,pre=probe("biased-hit",small,32)
assert pre[1]==pre[0] and again==biased
probe("biased-long",long_prompt)
load("source","plain")
probe("biased-ordinary",small,8)
detach("source")
detach("target")
clean,pre=probe("restored",small,32)
assert pre[1]==0 and clean==base_small
detach("pf")
detach("routes")
load("target","router")
panel("changed")
detach("target")
panel("detached",ref)
print("PASS")
