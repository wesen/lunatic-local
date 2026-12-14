#!/usr/bin/env python3
"""Replay GB10-017 requests and compare exact buffered and streamed channel bytes."""
import http.client
import json
from pathlib import Path
import runpy
import sys

here=Path(__file__).resolve().parent
c=runpy.run_path(sys.argv[2])
expect=json.loads((here/"02-expected.json").read_text())
port=int(sys.argv[1])
msg=c["msg"]
task=[msg(c["background"]())]
cases={
    "arithmetic":[msg(c["ARITH"])],
    "answer_stop":[msg(c["ARITH"])],
    "json":[msg(c["SCHEMA"])],
    "long":task,
    "key":task,
    "reverse":task+[dict(role="assistant",content="485217"),msg("Repeat that code in reverse order. Give only the digits.")],
}
assert set(cases)==set(expect)
model="default"
if port:
    conn=http.client.HTTPConnection("127.0.0.1",port,timeout=120)
    conn.request("GET","/v1/models")
    model=json.loads(conn.getresponse().read())["data"][0]["id"]
    conn.close()
print("SUITE",model,"flint_channels")
for k,turns in cases.items():
    ref=expect[k]
    assert c["sha"](json.dumps(turns,sort_keys=True))==ref["history_sha256"]
    print("INPUT",k,ref["history_sha256"])
    if not port:
        continue
    for stream in (True,False):
        params={"stop":["408"]} if k=="answer_stop" else {}
        row=c["send"](port,model,k,turns,ref["limit"],stream=stream,**params)
        for key in ("text","digest","reasoning_chars","finish"):
            assert row[key]==ref[key],(k,stream,key,row[key],ref[key])
        for key,val in ref["usage"].items():
            assert row["usage"][key]==val,(k,stream,key,row["usage"],val)
        print("MATCH",k,stream,ref["usage"]["completion_tokens"],ref["reasoning_chars"],ref["finish"])
