#!/usr/bin/env python3
"""Allow reasoning to finish. Record whether the API sends a separate reasoning channel."""
import http.client,json,runpy,sys
from pathlib import Path
here=Path(__file__).resolve().parent
c=runpy.run_path(str(here.parents[1]/"GB10-011--gb10-validation-across-cuda-model-families"/"scripts/07-stream.py"))
port=int(sys.argv[1])
conn=http.client.HTTPConnection("127.0.0.1",port)
conn.request("GET","/v1/models")
model=json.loads(conn.getresponse().read())["data"][0]["id"]
conn.close()
print("SUITE",model,"complete")
def check(name,turns,expected):
    # Agent guide recommends at least 1024 for reasoning models.
    r=c["send"](port,model,name,turns,1024)
    raw=r["text"].strip()
    last=raw.rsplit("</think>",1)[-1].strip()
    print("FINAL",name,r["finish"],r["usage"]["completion_tokens"],"reasoning_chars",r["reasoning_chars"],
          "literal",raw==expected,"parsed",r["finish"]=="stop" and last==expected,repr(last[:80]))
    return last
msg=c["msg"]
check("arithmetic",[msg(c["ARITH"])],"408")
t=[msg(c["background"]())]
answer=check("key",t,"485217")
t.extend([dict(role="assistant",content=answer),msg("Repeat that code in reverse order. Give only the digits.")])
check("reverse",t,"712584")
