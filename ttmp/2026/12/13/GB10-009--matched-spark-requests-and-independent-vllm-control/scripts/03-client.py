#!/usr/bin/env python3
"""Use the GB10-004 SSE clock on vLLM. Capture fresh counters between requests and raw IDs afterwards."""
import ast
import hashlib
import http.client
import json
from pathlib import Path
import re
import statistics
import sys
import time

port=18671
model="thinkingmachines/Inkling-2-Mini"
data=Path(sys.argv[1]).read_bytes()
assert hashlib.sha256(data).hexdigest()=="47a1ada8082a615aa24a4f05323378e51595da09270d18635595994c1073e7aa"
cases=next(ast.literal_eval(a.value) for a in ast.parse(data).body if isinstance(a,ast.Assign)
           and getattr(a.targets[0],"id","")=="PROMPTS")


def request(path,body=None):
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=120)
    if body is None:
        c.request("GET",path)
    else:
        c.request("POST",path,json.dumps(body),{"Content-Type":"application/json"})
    r=c.getresponse()
    if r.status!=200:
        raise RuntimeError((r.status,r.read()[:500]))
    return c,r


def once(path,body=None):
    c,r=request(path,body)
    v=r.read()
    c.close()
    return v


def counts():
    metrics=once("/metrics").decode()
    result={}
    for key in ("num_drafts_total","num_draft_tokens_total","num_accepted_tokens_total"):
        rows=re.findall(r"^vllm:spec_decode_"+key+r"\{[^}]*\} ([0-9.e+]+)$",metrics,re.M)
        result[key]=int(sum(map(float,rows)))
    return result


def chat(p,n):
    return dict(model=model,messages=[dict(role="user",content=p)],temperature=0,
                max_tokens=n,reasoning_effort="low")


endpoint="/v1/chat/completions"


def stream(name,prompt,rep):
    payload=dict(chat(prompt,160),stream=True,stream_options=dict(include_usage=True),top_p=1,ignore_eos=True)
    start=time.monotonic_ns()
    c,r=request(endpoint,payload)
    times=[];reason=[];answer=[];usage=None;finish=None
    for line in r:
        if not line.startswith(b"data:"):
            continue
        data=line[5:].strip()
        if data==b"[DONE]":
            break
        j=json.loads(data)
        usage=j.get("usage") or usage
        for item in j.get("choices",[]):
            finish=item.get("finish_reason") or finish
            d=item.get("delta",{})
            a=d.get("content") or ""
            b=d.get("reasoning_content") or d.get("reasoning") or ""
            if a or b:
                times.append(time.monotonic_ns()-start)
                reason.append(b);answer.append(a)
    c.close()
    text="".join(reason)+"\0"+"".join(answer)
    n=usage["completion_tokens"]
    row=dict(name=name,rep=rep,count=n,ttft_ms=times[0]*1e-6,elapsed_ns=times[-1]-times[0],
             timestamps_ns=times,events=len(times),usage=usage,finish=finish,
             digest=hashlib.sha256(text.encode()).hexdigest(),decode_tps=(n-1)*1e9/(times[-1]-times[0]))
    print("ROW",json.dumps(row,separators=(",",":")),flush=True)
    return row


print("PROMPTS",json.dumps(cases),flush=True)
canary=json.loads(once(endpoint,chat("What is 17 times 24? Give the number and nothing else.",512)))
print("CANARY",canary["choices"][0]["message"]["content"],flush=True)
stream("warmup","Explain why fresh snow looks white.",-1)
first=prev=counts()
rows=[]
for rep in range(3):
    for name,prompt in cases:
        rows.append(stream(name,prompt,rep))
        after=counts()
        print("COUNTERS",name,rep,json.dumps({k:after[k]-prev[k] for k in after}),flush=True)
        prev=after
print("TOTALS",json.dumps({k:after[k]-first[k] for k in after}),flush=True)
print("MEDIANS",json.dumps(dict(pooled=statistics.median(r["decode_tps"] for r in rows),
      **{k:statistics.median(r["decode_tps"] for r in rows if r["name"]==k) for k,_ in cases})),flush=True)
# Keep token reporting separate from timing. vLLM returns raw token lists on non-stream calls.
for name,prompt in cases:
    body=dict(chat(prompt,160),stream=False,top_p=1,ignore_eos=True,return_token_ids=True)
    out=json.loads(once(endpoint,body))
    choice=out["choices"][0]
    print("IDS",name,json.dumps({"prompt":out.get("prompt_token_ids"),"generated":choice.get("token_ids"),
                                "usage":out["usage"]}),flush=True)
