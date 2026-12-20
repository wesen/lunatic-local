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

socket="private/operator5.sock"
def attach(name):
    ctl("attach",name,"dc-"+name+".json")
def drain(name):
    rows=[]
    while True:
        v=ctl("drain",name)
        assert not v["lost"]
        if not v["events"]:return rows
        rows+=v["events"]
ref=request()[:2]
times={name:[] for name in ("off","widths","stream")}
for name in [*times,*reversed(times)]:
    if name!="off":attach(name)
    reply=request()
    assert reply[:2]==ref
    times[name].append(reply[2])
    if name=="stream":assert len(drain(name))>0
    if name!="off":ctl("detach",name)
print("times_ms",times)
names=["requests","prefill","draft","verify","samples","stream","latency","acceptance"]
for n in names:attach(n)
for limit in (1,64):
    result=request(limit)
    events={n:drain(n) for n in names}
    print(limit,result,{k:len(v) for k,v in events.items()})
    assert len({e["request"] for group in events.values() for e in group})==1
    assert len(events["requests"])==len(events["latency"])==len(events["prefill"])==1
    assert len(events["stream"])==len(events["verify"])
    assert len(events["draft"])==len(events["verify"])+(limit>1)
    assert len(events["samples"])==1+sum(e["values"][1] for e in events["verify"])
    assert events["latency"][0]["values"][0]==limit
print(ctl("inspect","acceptance"))
for n in names:ctl("detach",n)
print("PASS")
