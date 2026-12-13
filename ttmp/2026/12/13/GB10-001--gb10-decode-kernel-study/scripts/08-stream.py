"""Read the three public benchmark prompts as data. Run only this local client."""
import ast, hashlib, http.client, json, statistics, time
from pathlib import Path
tree = ast.parse(Path("ref.py").read_text())
cases = next(ast.literal_eval(a.value) for a in tree.body if isinstance(a,ast.Assign)
             and getattr(a.targets[0],"id","")=="PROMPTS")
def measure(prompt):
    c=http.client.HTTPConnection("127.0.0.1",18671,timeout=120)
    payload=dict(model="default", messages=[dict(role="user",content=prompt)],
                 stream=True,stream_options=dict(include_usage=True),max_tokens=160,
                 temperature=0,top_p=1,reasoning_effort="low",ignore_eos=True)
    t=time.monotonic()
    c.request("POST","/v1/chat/completions",json.dumps(payload),{"Content-Type":"application/json"})
    r=c.getresponse()
    if r.status!=200: raise RuntimeError(r.read()[:500])
    times=[]; reason=[]; answer=[]; usage=None
    for line in r:
        if not line.startswith(b"data:"): continue
        data=line[5:].strip()
        if data==b"[DONE]": break
        j=json.loads(data)
        usage=j.get("usage") or usage
        for item in j.get("choices",[]):
            d=item.get("delta",{})
            a=d.get("content") or ""
            b=d.get("reasoning_content") or d.get("reasoning") or ""
            if a or b:
                times.append(time.monotonic())
                reason.append(b); answer.append(a)
    c.close()
    n=usage["completion_tokens"]
    digest=hashlib.sha256(("".join(reason)+"\0"+"".join(answer)).encode()).hexdigest()
    return (n-1)/(times[-1]-times[0]), n, (times[0]-t)*1e3, digest, len(times)
measure("Explain why fresh snow looks white.")
speeds=[]
for rep in range(3):
    for name,prompt in cases:
        rate,n,ttft,sha,deltas=measure(prompt)
        print(rep,name,round(rate,2),n,round(ttft,2),sha,deltas,flush=True)
        speeds.append(rate)
print("median",statistics.median(speeds))
