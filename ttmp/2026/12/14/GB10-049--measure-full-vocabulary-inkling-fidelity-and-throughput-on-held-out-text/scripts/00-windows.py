#!/usr/bin/env python3
"""Fixed causal windows. No model generation, prompt markers or reference answers are involved."""
from pathlib import Path
import hashlib,sys,json
from tokenizers import Tokenizer

def get(p,digest):
    b=Path(p).read_bytes()
    h=hashlib.sha256(b).hexdigest()
    print("SHA256",p,h)
    assert h==digest
    return b.decode("utf-8-sig")
tok="/model/tokenizer.json"
get(tok,"7f332727f9a3f093dd452a39cc978e6757627e5dad1b0673aa4e75174f236dd6")
t=Tokenizer.from_file(tok)
prose=get("11-0.txt","a3a27f8edbf7fcd9b8ba8435494440e24952deaa3e2f2d65192d4cb7ca403754")
prose=prose[prose.index("Alice was beginning to get"):].replace("\r\n","\n")
code=get("lib.rs","1a94d81d20193b52d340abd75ac5f47c0d82e1a0cd146c7df7f2af3d401de09a")
# Original machine-produced trace. Serializations include failed lookups and a verified state update.
trace=[dict(role="system",content="Return an inventory of all sites with overdue meter checks. Use the records service for each region. Store the updated count for the next scheduled visit."),
       dict(role="user",content="Start with Cedar, then Delta and Lake. Report the site IDs and the total.")]
total=0
for i,region in enumerate(["Cedar","Delta","Lake"]):
    def call(name,args):
        key=f"op-{len(trace):03d}"
        trace.append(dict(role="assistant",tool_calls=[dict(id=key,type="function",function=dict(name=name,arguments=args))]))
        return key
    def result(key,data):
        trace.append(dict(role="tool",tool_call_id=key,content=data))
    if i==1:
        result(call("meters",dict(region="Dleta",active=True)),dict(missing_region="Dleta",suggestion="Delta"))
    key=call("meters",dict(region=region,active=True))
    meters=[dict(site=region[0]+str(417+13*i+j),days_since_check=4+(17*j+31*i)%82,limit=30+(j%2)*15) for j in range(5)]
    result(key,dict(region=region,rows=meters))
    ids=[m["site"] for m in meters if m["days_since_check"]>m["limit"]]
    total+=len(ids)
    result(call("store",dict(region=region,overdue=ids)),dict(updated=len(ids),total=total))
trace.append(dict(role="assistant",content=f"{total} visits are overdue. The counts are stored."))
tool="\n".join(json.dumps(r,separators=(",",":")) for r in trace)
out={}
for tag,text in (("prose",prose),("code",code),("tool",tool)):
    ids=t.encode(text,add_special_tokens=False).ids
    assert len(ids)>512 and min(ids)>=0 and max(ids)<200000
    out[tag]=ids[:512]
    print("WINDOW",tag,len(ids),512,hashlib.sha256(json.dumps(out[tag]).encode()).hexdigest())
    assert t.decode(ids,skip_special_tokens=False)==text
raw=json.dumps(out,separators=(",",":"))
print("LOCK",hashlib.sha256((raw+"\n").encode()).hexdigest())
print("IDS",raw)
