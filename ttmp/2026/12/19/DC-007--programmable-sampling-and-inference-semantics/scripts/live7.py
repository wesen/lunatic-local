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

socket="private/operator7b.sock"
for n in ("control","mask","sampler","square"):
    if n!="control":ctl("attach","target","dc-"+n+".json")
    for temp in (0.0,0.8):
        for mode in ("draft","plain"):
            if mode=="plain":ctl("attach","source","dc-plain.json")
            try:
                first=request(1,temp)
                partial=request(7,temp)
                warm=request(64,temp)
                rows=[request(64,temp) for _ in range(3)]
                print(n,temp,mode,"first",first[0],"partial",partial[0],"64",rows,
                      "median_ms",median(r[2] for r in rows))
                assert all(r[:2]==warm[:2] for r in rows)
                hashes=(first[0],partial[0],warm[0])
                if mode=="draft":ref=hashes
                else:
                    print("matching by length",[a==b for a,b in zip(ref,hashes)])
                    assert ref==hashes
                if n=="square":
                    if temp==0: square_zero=hashes
                    else: assert square_zero==hashes
            finally:
                if mode=="plain":ctl("detach","source")
    if n!="control":
        print(ctl("inspect","target"))
        ctl("detach","target")
print("PASS")
