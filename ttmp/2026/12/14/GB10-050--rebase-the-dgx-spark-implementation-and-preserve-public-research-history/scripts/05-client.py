"""Replay the same bounded and completed text requests through the new Responses API."""
import hashlib, http.client, json, sys
from collections import defaultdict
port,family=sys.argv[1:]
def request(obj,stream):
    body=json.dumps(dict(obj,stream=stream),separators=(",",":"))
    c=http.client.HTTPConnection("127.0.0.1",int(port),timeout=1800)
    c.request("POST","/v1/responses",body,{"Content-Type":"application/json"})
    r=c.getresponse()
    assert r.status==200,(r.status,r.read())
    if stream:
        events=[json.loads(line[5:]) for line in r if line.startswith(b"data:")]
        assert events[0]["type"]=="response.created"
        result=events[-1]["response"]
        assert events[-1]["type"]=="response."+result["status"]
        output=[e["item"] for e in events if e["type"]=="response.output_item.done"]
        assert output==result["output"]
        pieces=defaultdict(str)
        for e in events:
            if e["type"] in {"response.output_text.delta","response.reasoning_text.delta"}:
                pieces[e["item_id"]]+=e["delta"]
        assert {item["id"]:item["content"][0]["text"] for item in output}==pieces
    else:
        result=json.loads(r.read())
    c.close()
    u=result["usage"]
    assert result["object"]=="response" and u["input_tokens"]+u["output_tokens"]==u["total_tokens"]
    text=[(item["type"],item["content"][0]["text"]) for item in result["output"]]
    # A one-token Flint budget can be spent entirely on the opening control token.
    if not text:
        assert result["status"]=="incomplete" and u["output_tokens"]==obj["max_output_tokens"]==1
    assert all(t for _,t in text)
    print("RESPONSE",json.dumps(dict(family=family,request_sha256=hashlib.sha256(body.encode()).hexdigest(),
        stream=stream,body=obj,status=result["status"],usage=u,text=text),separators=(",",":")))
    return result["status"],text,u["input_tokens"],u["output_tokens"]
for prompt,limit,effort in [
        ("What is 17 times 24? Give the number and nothing else.",64,"none"),
        ("Write a complete, well-structured Python LRU cache class with get, put, and 5 unit tests.",1,"none"),
        ("What is the product of 17 and 24? Return only the number.",64,"low")]:
    obj=dict(input=prompt,temperature=0,top_p=1,reasoning=dict(effort=effort),max_output_tokens=limit,store=False)
    a,b=[request(obj,s) for s in (False,True)]
    print("CONSISTENT",family,limit,effort,a==b,a[0],a[-1])
