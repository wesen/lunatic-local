#!/usr/bin/env python3
"""Only public fixture prompts are mounted. Each request returns prompt and completion IDs."""
from pathlib import Path
import sys,json,http.client,time,hashlib
mode=sys.argv[1]
p=Path(__file__).with_name("00-input.json")
assert hashlib.sha256(p.read_bytes()).hexdigest()=="7b8deca0bd7bed89ae8f1624b77063c19747fd788594d1bb472f8ff6e3995133"
rows=json.loads(p.read_bytes())
print("MODE",mode,"requests",len(rows))
for row in rows:
    assert set(row)=={"key","prompt","limit"}
    body=dict(model="thinkingmachines/Inkling-2-Mini",messages=[dict(role="user",content=row["prompt"])],
              temperature=0,max_tokens=row["limit"],stream=False,top_p=1,reasoning_effort="low",return_token_ids=True)
    conn=http.client.HTTPConnection("127.0.0.1",18671,timeout=120)
    t0=time.monotonic_ns()
    conn.request("POST","/v1/chat/completions",body=json.dumps(body),headers={"Content-Type":"application/json"})
    resp=conn.getresponse()
    data=resp.read()
    dt=time.monotonic_ns()-t0
    if resp.status!=200:raise RuntimeError(resp.status,data[:460])
    d=json.loads(data)
    conn.close()
    ch,=d["choices"]
    input_ids=d["prompt_token_ids"]
    generated=ch["token_ids"]
    np=d["usage"]["prompt_tokens"]
    n=d["usage"]["completion_tokens"]
    assert len(input_ids)==np and len(generated)==n
    payload=dict(key=row["key"],mode=mode,prompt=input_ids,np=np,ids=generated,n=n,elapsed_ns=dt,
                 answer_api=ch["message"].get("content"),finish=ch["finish_reason"],usage=d["usage"])
    print("RAW",json.dumps(payload,separators=(",",":")),flush=True)
print("END",mode)
