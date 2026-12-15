"""Replay a warm-up, unchanged history, appended turn, branch miss and decision requests."""
import hashlib,json,sys,time,urllib.request,urllib.error
base=sys.argv[1]+"/v1"
model=json.load(urllib.request.urlopen(base+"/models"))["data"][0]["id"]
print("MODEL",model)
def post(api,body):
    req=urllib.request.Request(base+"/"+api,json.dumps(dict(body,model=model)).encode(),{"Content-Type":"application/json"})
    return urllib.request.urlopen(req,timeout=180)
def ask(label,turns,extra={}):
    start=time.monotonic()
    first=None
    text=""
    reason=""
    with post("chat/completions",dict(messages=turns,temperature=0,max_tokens=32,stream=True,
               stream_options=dict(include_usage=True),reasoning_effort="none",**extra)) as r:
        for line in r:
            if not line.startswith(b"data:"):continue
            payload=line[5:].strip()
            if payload==b"[DONE]":break
            x=json.loads(payload)
            if x.get("usage"):usage=x["usage"]
            for c in x["choices"]:
                d=c["delta"]
                text+=d.get("content") or ""
                reason+=d.get("reasoning_content") or ""
                if text or reason:first=first or time.monotonic()-start
    print("CASE",label,usage["prompt_tokens"],usage["prompt_tokens_details"]["cached_tokens"],
          usage["completion_tokens"],round(first*1000,3),hashlib.sha256((reason+"\\0"+text).encode()).hexdigest(),flush=True)
    return text
q="What is 17 times 24? Output just the number."
msg=lambda s:dict(role="user",content=s)
ask("warm",[msg(q)])
padding="".join(f"Line {n} contains an ordinary project update.\n" for n in range(800))
turns=[msg("Ignore this numbered list.\n"+padding+q)]
a=ask("cold",turns)
b=ask("repeat",turns)
extended=turns+[dict(role="assistant",content=a),msg("Repeat just the number.")]
ask("append",extended)
ask("miss",[msg("Changed first line. "+q)])
ask("append_cold",extended)
ask("edit",[msg("Ignore this numbered list.\n"+padding+"What is 15 times 20? Output just the number.")])
state="The subscription was charged twice last Tuesday. Please refund the duplicate payment."
for api in ["decisions","systemone"]:
    body={"input":state,"questions":[dict(id="refund",type="predicate",name="refund",instructions="Does the customer want a refund?")]} if api=="decisions" else dict(state=state,questions=dict(refund=dict(type="noul",instructions="Does the customer want a refund?"),shipping=dict(type="noul",instructions="Is a shipment late?")))
    try:
        with post(api,body) as r:print(api,r.status,r.read().decode(),flush=True)
    except urllib.error.HTTPError as e:print(api,e.code,e.read().decode(),flush=True)
