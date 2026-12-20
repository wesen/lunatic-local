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
    cache=res['usage'].get('prompt_tokens_details',{}).get('cached_tokens',0)
    return cache,res['usage']['prompt_tokens'],hashlib.sha256(msg.encode()).hexdigest()[:16],res["usage"]["completion_tokens"],round(dt*1000,2)

socket="private/operator9.sock"
# Use the same instructions for shadow and active decisions.
f=json.load(open("dc-feedback.json"))
f["handlers"][1]["shadow"]=True
with open("feedback-shadow.json","w") as out:json.dump(f,out)
seen=[]
for name in ("detached","shadow","active","active","shadow","detached"):
    if name!="detached":
        file="dc-feedback.json" if name=="active" else "feedback-shadow.json"
        ctl("attach","p",file)
    request()
    row=request()
    print(name,*row)
    seen.append(row[2])
    assert row[0]==row[1]
    if name!="detached":
        snap=ctl("inspect","p")
        counts=snap["counts"]
        print("histogram observations",sum(sum(v.values()) for k,v in counts.items() if k.startswith("latency")),
              "dropped",snap["dropped"],"actions",{k:v for k,v in counts.items() if "/" in k})
        print("completion",[(e["request"],e["values"]) for e in ctl("drain","p")["events"]])
        ctl("detach","p")
print("unique outputs",len(set(seen)))
ctl("attach","p","dc-feedback.json")
payload=dict(model="q4",messages=[dict(role="user",content="Write a very long story.")],
             stream=True,max_tokens=512,temperature=0,reasoning_effort="none")
req=urllib.request.Request("http://127.0.0.1:18764/v1/chat/completions",json.dumps(payload).encode(),{"Content-Type":"application/json"})
with urllib.request.urlopen(req,timeout=120) as f:
    while b"content" not in (line:=f.readline()) and line:pass
time.sleep(.2)
print("reused",request())
print("cancel/reuse",[(e["request"],e["values"]) for e in ctl("drain","p")["events"]])
ctl("detach","p")
