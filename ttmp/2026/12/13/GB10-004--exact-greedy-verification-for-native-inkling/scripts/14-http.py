#!/usr/bin/env python3
"""One-user SSE benchmark. Read upstream prompts as literals, never as code."""
import ast, hashlib, http.client, json, statistics, sys, time
from pathlib import Path

port=int(sys.argv[1])
upstream=Path(sys.argv[2]).read_bytes()
assert hashlib.sha256(upstream).hexdigest()=="47a1ada8082a615aa24a4f05323378e51595da09270d18635595994c1073e7aa"
cases=next(ast.literal_eval(a.value) for a in ast.parse(upstream).body if isinstance(a,ast.Assign)
           and getattr(a.targets[0],"id","")=="PROMPTS")
def call(body):
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=120)
    c.request("POST","/v1/chat/completions",json.dumps(body),{"Content-Type":"application/json"})
    r=c.getresponse()
    if r.status!=200:
        raise RuntimeError(r.read()[:500])
    return c,r

def chat(prompt,limit):
    return dict(model="default",messages=[dict(role="user",content=prompt)],
                temperature=0,reasoning_effort="low",max_tokens=limit)
def stream(name,prompt,rep):
    payload=dict(chat(prompt,160),stream=True,stream_options=dict(include_usage=True),top_p=1,ignore_eos=True)
    start=time.monotonic_ns()
    c,r=call(payload)
    times=[]; reason=[]; answer=[]; usage=None; finish=None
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
                reason.append(b); answer.append(a)
    c.close()
    text="".join(reason)+"\0"+"".join(answer)
    n=usage["completion_tokens"]
    row=dict(name=name,rep=rep,count=n,ttft_ms=times[0]*1e-6,elapsed_ns=times[-1]-times[0],
             timestamps_ns=times,events=len(times),usage=usage,finish=finish,
             digest=hashlib.sha256(text.encode()).hexdigest(),decode_tps=(n-1)*1e9/(times[-1]-times[0]))
    print("ROW",json.dumps(row,separators=(",",":")),flush=True)
    return row

print("PROMPTS",json.dumps(cases),flush=True)
c,r=call(chat("What is 17 times 24? Give the number and nothing else.",512))
print("CANARY",json.loads(r.read())["choices"][0]["message"]["content"],flush=True)
c.close()
stream("warmup","Explain why fresh snow looks white.",-1)
rows=[stream(name,prompt,rep) for rep in range(3) for name,prompt in cases]
def median(items):
    return statistics.median(r["decode_tps"] for r in items)
print("MEDIANS",json.dumps(dict(pooled=median(rows),**{name:median([r for r in rows if r["name"]==name]) for name,_ in cases})))
print("COUNTS",[r["count"] for r in rows])
