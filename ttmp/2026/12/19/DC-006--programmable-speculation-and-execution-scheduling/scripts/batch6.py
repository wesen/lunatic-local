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

from concurrent.futures import ThreadPoolExecutor
socket="private/operator6b.sock"
def pair():
    with ThreadPoolExecutor(2) as pool:
        return list(pool.map(lambda p:request(64,0.0,p),["List typical tree algorithms.","List potential indexing algorithms."]))
print("control",pair())
print("repeat control",pair())
ctl("attach","scheduler","dc-batch.json")
try:
    print("policy",pair())
    print("repeat policy",pair())
    meta=ctl("inspect","scheduler")
    print(meta)
    assert meta["calls"]>0
finally:
    ctl("detach","scheduler")
