#!/usr/bin/env python3
"""Keep the prompt as an array of IDs and return scores keyed by the original token IDs."""
from pathlib import Path
import json,sys,http.client

rows=json.loads(Path(__file__).with_name("00-ids.json").read_text())
mode=sys.argv[1]

def query(prompt,n,**args):
    body=dict(model="thinkingmachines/Inkling-2-Mini",prompt=prompt,max_tokens=n,temperature=0,
              ignore_eos=True,top_p=1,return_token_ids=True,add_special_tokens=False,stream=False,**args)
    conn=http.client.HTTPConnection("127.0.0.1",18671,timeout=120)
    conn.request("POST","/v1/completions",body=json.dumps(body),headers={"Content-Type":"application/json"})
    rsp=conn.getresponse()
    payload=rsp.read()
    conn.close()
    if rsp.status!=200:raise RuntimeError(rsp.status,payload[:510])
    reply=json.loads(payload)
    c,=reply["choices"]
    assert c["prompt_token_ids"]==prompt
    assert reply["usage"]["prompt_tokens"]==len(prompt)
    assert len(c["token_ids"])==n
    return c

def top(c):
    logits=c["logprobs"]["top_logprobs"]
    assert len(logits)==len(c["token_ids"])
    out=[]
    for a,d in zip(c["token_ids"],logits,strict=True):
        result={int(k.removeprefix("token_id:")):v for k,v in d.items()}
        assert len(result)>=2 and a in result
        out.append(result)
    return out

def emit(tag,*parts):
    print(tag,*(json.dumps(p,separators=(",",":")) if isinstance(p,(dict,list)) else p for p in parts),flush=True)

# Executed after the frozen GB10-045 query() implementation in the same client process.
import hashlib
assert mode=="ordinary" and list(rows)==["prose","code","tool"]
assert hashlib.sha256(Path(__file__).with_name("00-ids.json").read_bytes()).hexdigest()=="7fdf278edca5fbd30ce6e5e230d6c1fa3c53418492b24a42541fd658c8d127d9"
probe=query(rows["tool"][:2],1,prompt_logprobs=20)["prompt_logprobs"][-1]
assert 20<=len(probe)<=21 and str(rows["tool"][1]) in probe
print("PASS prompt_logprobs",len(probe),flush=True)
for name,ids in rows.items():
    scores=query(ids,1,prompt_logprobs=20)["prompt_logprobs"]
    assert len(ids)==len(scores)==512
    for j in range(256,512):
        lp=scores[j]
        assert 20<=len(lp)<=21 and str(ids[j]) in lp
        emit("VF",name,j,ids[j],{int(k):v["logprob"] for k,v in lp.items()})
print("DONE 768",flush=True)
