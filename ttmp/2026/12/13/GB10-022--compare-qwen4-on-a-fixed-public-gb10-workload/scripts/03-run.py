#!/usr/bin/env python3
"""Replay pinned ninfer cases through the existing GB10 client. Emits raw requests by hash and timed outputs."""
import hashlib
import http.client
import json
from pathlib import Path
import runpy
import sys
from time import monotonic_ns

HERE = Path(__file__).resolve().parent
shared = HERE.parents[1] / "GB10-011--gb10-validation-across-cuda-model-families" / "scripts/07-stream.py"
send = runpy.run_path(str(shared))["send"]
port, suite, mode = int(sys.argv[1]), sys.argv[2], sys.argv[3]
raw = (HERE / "inputs.json").read_bytes()
assert hashlib.sha256(raw).hexdigest() == "394ae5f1a969e366246367178eaffa8dd6b5e6c82434c8e2ae51506beb522f51"
dataset = json.loads(raw)
fixtures = dataset["fixtures"]
seed = dataset["seed"]
print("PROFILE", dataset["rev"], suite, mode, seed)
if suite == "corpus":
    jobs = dataset["jobs"]
elif suite == "scenarios":
    jobs = [(i,k,seed) for i,(k,f) in enumerate(fixtures.items()) if k.startswith("scenario_")]
elif suite == "saturation":
    jobs = [(0,dataset["saturation"],seed)]
elif suite == "smoke":
    jobs = [(i,k,seed) for i,k in enumerate((dataset["saturation"],"long_decode_aime26_01"))]
else:
    raise ValueError(suite)
assert mode in ("greedy","sample","penalty")
if port == 0:
    print("DRY",len(jobs),len({(k,s) for _,k,s in jobs}),sum(fixtures[k]["thinking"] for _,k,s in jobs))
    sys.exit()
c = http.client.HTTPConnection("127.0.0.1",port,timeout=120)
c.request("GET","/v1/models")
info = json.loads(c.getresponse().read())["data"][0]
c.close()
model = info["id"]
needed = 131072 if suite == "corpus" else 16384
assert info["max_model_len"] >= needed,info
print("SERVICE",model,info["max_model_len"])
print("SUITE",model,suite)

def request(i,name,sd,idx,limit=None):
    f = fixtures[name]
    think = f["thinking"]
    settings = dict(reasoning_effort="high" if think else "none",chat_template_kwargs={"enable_thinking":think},seed=sd)
    if mode != "greedy":
        settings.update(temperature=0.6,top_p=0.95,top_k=20,min_p=0.0)
    if mode == "penalty":
        settings.update(presence_penalty=1.0,frequency_penalty=0.0)
    cap = limit or f["max_tokens"]
    print("SEND",idx,i,name,sd,cap,f["category"],json.dumps(settings,separators=(",",":")),flush=True)
    return send(port,model,name,f["messages"],cap,rep=idx,stream=False,timeout=86400,**settings)

request(-1,dataset["warmup"],seed,-1)
start = monotonic_ns()
totals = [0,0,0]
for idx,(i,name,sd) in enumerate(jobs):
    cap = {"smoke":128,"saturation":8192}.get(suite)
    r = request(i,name,sd,idx,cap)
    u = r["usage"]
    n = u["completion_tokens"]
    assert 0 < n <= r["limit"], (name,n,r["limit"])
    assert (u.get("prompt_tokens_details") or {}).get("cached_tokens",0)==0
    totals = [a+b for a,b in zip(totals,(u["prompt_tokens"],n,n-1))]
    print("DONE",idx,name,"prompt",u["prompt_tokens"],"output",n,"reason_chars",r["reasoning_chars"],
          "finish",r["finish"],"wall_tps",round(r["wall_tps"],4),
          "elapsed_s",(monotonic_ns()-start)/1e9,flush=True)
elapsed = (monotonic_ns()-start)/1e9
print("SUMMARY requests",len(jobs),"totals",totals,"elapsed",elapsed,"throughput",totals[2]/elapsed)
