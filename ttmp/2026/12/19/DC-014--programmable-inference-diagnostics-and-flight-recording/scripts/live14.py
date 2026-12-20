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
    assert res['usage']['prompt_tokens_details']['cached_tokens']==res['usage']['prompt_tokens']
    return hashlib.sha256(msg.encode()).hexdigest()[:16],res["usage"]["completion_tokens"],round(dt*1000,2)

from threading import Event, Thread
socket="private/operator14.sock"
identities=set()
# Check output on a warmed request. The first call can be cold.
try: request()
except (KeyError,AssertionError):pass
order=["off","armed","delivery","continuous"]
for mode in order+order[::-1]:
    armed=mode!="off"
    if armed:
        ctl("attach","p","dc-diagnostics.json" if mode=="armed" else "dc-delivery.json")
    request()
    pages=[]
    def drain():
        events=ctl("drain","p")["events"]
        pages.extend(events)
        return len(events)
    done=Event()
    def collect():
        while not done.is_set():
            drain()
    if mode=="continuous":
        reader=Thread(target=collect)
        reader.start()
    row=request()
    identities.add(row[0])
    done.set()
    if mode=="continuous":reader.join()
    print(mode,row)
    if armed:
        state=ctl("inspect","p")
        while drain():pass
        print("pair",state["counts"],{k:state[k] for k in ["calls","overwritten","recorded","captures","generated","lost","queued"]})
        assert state["generated"]==len(pages)+state["lost"] and not state["lost"]
        if mode=="armed":
            assert not pages and not state["counts"].get("anomalies")
        else:
            assert pages and all(e["capture"]["reason"]=="delivery_gap" for e in pages)
            last=pages[-1]
            assert last["values"][3]>last["values"][4]
            print("retained",len(pages),"last",last["capture"],last["values"])
        ctl("detach","p")
assert len(identities)==1
print("all identical",identities)
