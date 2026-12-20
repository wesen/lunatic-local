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

socket="private/operator4.sock"
print("initial",ctl("list"))
reference=request()
print("warmup",reference)
rows={}
for method in ["off","widths","widths","off"]:
    if method!="off": print(ctl("attach","probe","dc-widths.json"))
    row=request()
    assert row[:2]==reference[:2],row
    rows.setdefault(method,[]).append(row[2])
    if method!="off":
        s=ctl("inspect","probe")
        print(s)
        assert s["calls"]==sum(s["counts"]["widths"].values())>1
        print(ctl("replace","probe","dc-first.json"))
        assert request()[:2]==row[:2]
        s=ctl("inspect","probe")
        print(s)
        assert sum(s["counts"]["first"].values())==1
        print(ctl("detach","probe"))
print("times_ms",rows,"median_ms",{k:median(v) for k,v in rows.items()})
print("final",ctl("list"))
