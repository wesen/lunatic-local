#!/usr/bin/env python3
"""Replay fixed, public OpenAI-compatible chat cases on loopback. One JSON object per request."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import http.client
import json
from pathlib import Path
import sys
from threading import Barrier
from time import monotonic_ns

# Same questions and decode cap as crates/cli/src/bin/perf_qwen4_cuda.rs.
CASES = {
    "code": "Write a complete, well-structured Python LRU cache class with get, put, and 5 unit tests.",
    "struct": "Generate a JSON array of 15 customer records with id, name, email, tier, and balance fields.",
    "prose": "Write a thoughtful essay about how local AI inference changes personal computing.",
}
ARITH = "What is 17 times 24? Give the number and nothing else."
SCHEMA = 'Return only valid JSON with two keys. Use the integer 37 for "count" and the string "eu" for "zone".'
def sha(s):
    return hashlib.sha256(s.encode()).hexdigest()


def msg(text):
    return {"role":"user","content":text}


def send(port,model,name,turns,limit,rep=0,stream=True,gate=None,timeout=1800,**extra):
    body=dict(model=model,messages=turns,max_tokens=limit,temperature=0,top_p=1,stream=stream,
              reasoning_effort="none",chat_template_kwargs={"enable_thinking":False})
    body.update(extra)
    if stream:
        body["stream_options"]={"include_usage":True}
    wire=json.dumps(body,separators=(",",":"))
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=timeout)
    times=[]; reason=[]; answer=[]; usage=None; finish=None; done=False; timings=None
    if gate is not None:
        gate.wait()
    start=monotonic_ns()
    c.request("POST","/v1/chat/completions",wire,{"Content-Type":"application/json"})
    r=c.getresponse()
    if r.status!=200:
        raise ValueError((name,r.status,r.read()[:800]))
    if stream:
        for line in r:
            if not line.startswith(b"data:"):continue
            event=line[5:].strip()
            if event==b"[DONE]":
                done=True
                break
            obj=json.loads(event)
            usage=obj.get("usage") or usage
            timings=obj.get("timings") or timings
            for choice in obj.get("choices",[]):
                finish=choice.get("finish_reason") or finish
                d=choice.get("delta") or {}
                a=d.get("content") or ""
                b=d.get("reasoning_content") or d.get("reasoning") or ""
                if a or b:
                    times.append(monotonic_ns()-start)
                    answer.append(a)
                    reason.append(b)
    else:
        obj=json.loads(r.read())
        choice=obj["choices"][0]; m=choice["message"]
        finish=choice["finish_reason"]; usage=obj["usage"]; done=True
        answer.append(m.get("content") or "")
        reason.append(m.get("reasoning_content") or m.get("reasoning") or "")
    end=monotonic_ns()
    c.close()
    if not done or usage is None or not finish:
        raise ValueError((name,done,usage,finish))
    n=usage["completion_tokens"]
    a,b="".join(answer),"".join(reason)
    span=times[-1]-times[0] if times else 0
    # Per-response rate includes hidden channels. Event count need not equal token count.
    row=dict(name=name,rep=rep,model=model,stream=stream,limit=limit,request_sha256=sha(wire),
        history_sha256=sha(json.dumps(turns,sort_keys=True)),usage=usage,finish=finish,
        digest=sha(b+"\0"+a),text=a,reasoning_chars=len(b),event_ns=times,
        first_ms=times[0]*1e-6 if times else None,wall_ms=(end-start)*1e-6,
        tps=(n-1)*1e9/span if span and n>1 else None,wall_tps=n*1e9/(end-start),timings=timings)
    print("REPLY "+json.dumps(row,separators=(",",":")),flush=True)
    return row


def background():
    # Public input, no dependence on the live worktree. Use a long real technical passage.
    s=Path("repo/README.md").read_text()
    assert sha(s)=="d4ca512f1a046c5ce4fd5af3b200b4f472f17b7ad4c561d8dda481589fe4ffc3"
    return ("Read the following project notes. A single lab record was added to these notes.\n"
            +s[:4200]+"\nLAB RECORD: The unique locker code for team OSPREY is 485217.\n"
            +s[4200:16600]+"\nWhat is the locker code in the added record? Reply with the six digits only.")


def main():
    port=int(sys.argv[1]); suite=sys.argv[2]
    if suite=="probe":
        print("source characters",len(background()),"request hash",sha(background()))
        gate=Barrier(2,timeout=5)
        with ThreadPoolExecutor(max_workers=2) as pool:
            print("concurrency probe",sorted(pool.map(lambda _:gate.wait(),range(2))))
        return
    c=http.client.HTTPConnection("127.0.0.1",port,timeout=120)
    c.request("GET","/v1/models"); model=json.loads(c.getresponse().read())["data"][0]["id"]; c.close()
    print("SUITE",model,suite,flush=True)
    def ask(name,text,limit,**kw):
        return send(port,model,name,[msg(text)],limit,**kw)
    result=ask("canary",ARITH,64,stream=False)
    print("CANARY",result["text"].strip()=="408",flush=True)
    if suite=="long":
        prompt=background()
        ans=ask("long",prompt,32)
        print("RETRIEVAL",ans["finish"]=="stop" and ans["text"].strip()=="485217",flush=True)
        turns=[msg(prompt),dict(role="assistant",content=ans["text"]),msg("Repeat that code in reverse order. Give only the digits.")]
        turn=send(port,model,"follow",turns,32)
        print("REVERSE",turn["finish"]=="stop" and turn["text"].strip()=="712584",flush=True)
        return
    if suite=="features":
        answer=ask("json",SCHEMA,64)
        try:value=json.loads(answer["text"])
        except json.JSONDecodeError:value=None
        print("JSON_MATCH",value==dict(count=37,zone="eu"))
        for rep in range(2):
            ask("seed","Name three common database indexes in a short sentence.",64,rep=rep,
                temperature=0.7,top_p=0.9,seed=37)
        ask("stop","Count from 1 to 10 using commas, starting with 1.",64,stop=["5"])
        return
    if suite=="parallel":
        for mode in ("serial","parallel"):
            gate=Barrier(2,timeout=120) if mode=="parallel" else None
            def one(k):
                return ask(mode+"-"+k,CASES[k],128,gate=gate)
            start=monotonic_ns()
            if gate is None:rows=list(map(one,("code","struct")))
            else:
                with ThreadPoolExecutor(max_workers=2) as pool:
                    rows=list(pool.map(one,("code","struct")))
            dt=(monotonic_ns()-start)*1e-9
            print("PAIR",mode,"seconds",dt,"wall_tokens_per_s",sum(r["usage"]["completion_tokens"] for r in rows)/dt)
        return
    assert suite=="single"
    ask("warmup","Explain why fresh snow looks white.",32)
    # Rotate across all start offsets so each case occupies every order position.
    keys=list(CASES)
    for rep in range(len(keys)):
        for key in keys[rep:]+keys[:rep]:
            ask(key,CASES[key],128,rep=rep)


if __name__=="__main__":
    main()
