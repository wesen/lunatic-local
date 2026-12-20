"""Run on an idle, isolated Qwen4 server with compiled programs in this directory."""
import json
import sys
import hashlib
from pathlib import Path
from statistics import mean
from math import ceil
from capture import Operator, capture, chat
from observatory import Capture

out=Path(sys.argv[1])
out.mkdir()
ctl=Operator("./lunatic-local","private/operator12b.sock")
assert not ctl("list")
body=dict(model="q4",seed=42,temperature=0,max_tokens=64,reasoning_effort="none",
          messages=[dict(role="user",content="Write a Python function for a stable priority queue and provide tests.")])
run=lambda:chat(18764,body)
manifest=dict(model="Qwen4",draft="DFlash2",device="GB10",backend="cuda",kv="fp8",
              workload="stable-priority-queue",slots=1,ctx=4096,chunk=512,
              seed=42,temperature=0,max_tokens=64,cache="immediate prime",route_layer=0,
              binary_sha256=hashlib.sha256(Path("lunatic-local").read_bytes()).hexdigest(),identities=Path("identities.txt").read_text().splitlines())

def attach(name,source):
    ctl("attach",name,"dc-"+source+".json")

def flush(name):
    while ctl("drain",name)["events"]:pass

for mode,source in [("native",None),("feedback","feedback"),("four","four")]:
    if source:attach("policy",source)
    attach("trace","observatory")
    run()
    flush("trace")
    records=capture(ctl,"trace",out/(mode+".jsonl"),dict(manifest,policy=mode),run)
    result=Capture(records)
    print(mode,result.accounting,result.issues,result.replay,records[-1]["output"]["digest"],flush=True)
    assert not result.issues and not result.replay
    ctl("detach","trace")
    if source:ctl("detach","policy")

def p95(values):
    return sorted(values)[ceil(.95*len(values))-1] if values else None

def measure(mode):
    if mode=="count":
        attach("load","expert-count")
    if mode in ("saturated","continuous"):
        attach("load","expert-flood")
    prime=run()
    armed=mode!="off"
    if armed:
        flush("load")
        pages=capture(ctl,"load",out/f"{mode}-{sequence}.jsonl",dict(manifest,policy="native"),run,
                      continuous=mode=="continuous")
        end=pages[-1]
        reply=end["output"]
        initial,final=pages[0]["stats"],end["stats"]
        ctl("detach","load")
        def delta(name):return final[name]-initial[name]
        drained=sum(len(p["events"]) for p in pages[1:-1])
        assert delta("generated")==drained+delta("lost")+final["queued"]
        if mode=="count":assert final["counts"]["errors"]["0"]==0
        if mode=="saturated":assert delta("lost")>0
        extra=dict(calls=delta("calls"),drained=drained,lost=delta("lost"),
                   generated=delta("generated"),queued=final["queued"],
                   observer_ns=delta("execution_ns"),collected_ns=end["collected_ns"])
    else:
        reply=run()
        extra={}
    assert reply["digest"]==prime["digest"] and reply["tokens"]==64
    return dict(mode=mode,digest=reply["digest"],tokens=reply["tokens"],cached=reply["cached"],
                client_gap_p95_ns=p95(reply["gaps_ns"]),elapsed_ns=reply["elapsed_ns"],**extra)

order=["off","count","saturated","continuous"]
panel=[]
for sequence,mode in enumerate(order+order[::-1]):
    row=measure(mode)
    panel.append(row)
    print(row,flush=True)
assert len(set(r["digest"] for r in panel))==1
(out/"overhead.jsonl").write_text("".join(json.dumps(row)+"\n" for row in panel))
for mode in order:
    selected=[r for r in panel if r["mode"]==mode]
    print("mean ms",mode,mean(r["elapsed_ns"] for r in selected)/1e6)
