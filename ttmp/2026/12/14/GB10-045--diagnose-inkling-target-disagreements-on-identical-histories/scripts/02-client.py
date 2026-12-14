#!/usr/bin/env python3
"""Keep the prompt as an array of IDs and return scores keyed by the original token IDs."""
from pathlib import Path
import json,sys,http.client

rows=json.loads(Path(__file__).with_name("00-fixed.json").read_text())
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

def probe():
    d=rows["math"]
    first=next(j for j,(x,y) in enumerate(zip(d["external"],d["native"],strict=True)) if x!=y)
    ids=d["prompt"]+d["external"][:first]
    c=query(ids,1,logprobs=2,return_tokens_as_token_ids=True)
    emit("PROBE",len(ids),c["token_ids"],top(c))
    p=query(ids+[d["external"][first]],1,prompt_logprobs=2)
    x=p["prompt_logprobs"]
    assert len(x)==len(ids)+1 and str(d["external"][first]) in x[-1]
    emit("PREFILL_PROBE",len(x),x[-1])

def history(d,k,h):
    # One parallel prompt score per position. Check the label alignment using the returned dictionary.
    g=d[h]
    ids=d["prompt"]+g
    r=query(ids,1,prompt_logprobs=2)
    scores=r["prompt_logprobs"]
    assert len(scores)==len(ids)
    for j,lp in enumerate(scores[len(d["prompt"]):]):
        assert str(g[j]) in lp
        emit("PF",k,h,j,g[j],{i:p["logprob"] for i,p in lp.items()})

def live(d,k,h):
    # Incrementally longer queries can hit a cached prefix. Their last row is always scored.
    for j,y in enumerate(d[h]):
        ids=d["prompt"]+d[h][:j]
        c=query(ids,1,logprobs=2,return_tokens_as_token_ids=True)
        lp=top(c)[0]
        if (c["token_ids"][0]!=y and y not in lp) or (h=="external" and d["prior"][j] not in lp):
            # Include the earlier native prediction as well as the generated label whenever possible.
            extra=[y] if h=="native" or d["prior"][j]==y else [y,d["prior"][j]]
            try:
                multi=query(ids,1,logprob_token_ids=extra,return_tokens_as_token_ids=True)
                extra_lp=multi["logprobs"]["top_logprobs"][0]
                assert c["token_ids"]==multi["token_ids"]
                lp.update({int(t.removeprefix("token_id:")):v for t,v in extra_lp.items()})
            except (RuntimeError,TypeError,KeyError) as e:
                emit("EXTRA_UNAVAILABLE",k,h,j,str(e)[:100])
        emit("LIVE",k,h,j,y,c["token_ids"][0],lp)

if mode=="offline":
    assert top(dict(token_ids=[2],logprobs=dict(top_logprobs=[{"token_id:2":-0.1,"token_id:486":-3.2}])))==[{2:-0.1,486:-3.2}]
    print("PASS token ID keys and sizes")
else:
    assert mode in ("ordinary","spec")
    emit("MODE",mode)
    for k,d in rows.items():
        c=query(d["prompt"],len(d["external"]))
        emit("FREE",k,c["token_ids"])
    probe()
    for k,d in rows.items():
        c=query(d["prompt"],len(d["external"]),logprobs=2,return_tokens_as_token_ids=True)
        emit("FREE_LP",k,c["token_ids"],top(c))
    if mode=="ordinary":
        for h in ("external","native"):
            for k,d in rows.items():history(d,k,h)
            for k,d in rows.items():live(d,k,h)
    emit("END",mode)
