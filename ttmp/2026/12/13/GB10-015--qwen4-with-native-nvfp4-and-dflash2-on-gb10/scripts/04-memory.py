#!/usr/bin/env python3
"""Measure only the launched service's page faults and storage reads around a fixed long pair."""
from pathlib import Path
import http.client
import json
import os
import runpy
import subprocess
import sys

source=Path(__file__).resolve().parents[2]/"GB10-011--gb10-validation-across-cuda-model-families"/"scripts/07-stream.py"
client=runpy.run_path(str(source))
port=int(sys.argv[1])
pid=int(sys.argv[2]) if port else os.getpid()
def counters():
    # Field 3 follows the final ')' in /proc/PID/stat. minflt and majflt are 10 and 12.
    stats=Path(f"/proc/{pid}/stat").read_text().rsplit(")",1)[1].split()
    io=Path(f"/proc/{pid}/io").read_text().splitlines()
    [read]=[int(row.split()[1]) for row in io if row.startswith("read_bytes:")]
    return (int(stats[7]),int(stats[9]),read)

if port==0:
    print("SELF minflt majflt read_bytes",*counters())
    raise SystemExit
c=http.client.HTTPConnection("127.0.0.1",port,timeout=120)
c.request("GET","/v1/models")
info=json.loads(c.getresponse().read())["data"][0]
c.close()
assert info["max_model_len"]==32768
print("SERVICE",info["id"],info["max_model_len"])
for suite in ("single","features"):
    subprocess.run([sys.executable,"-u",str(source),str(port),suite],check=True)

prompt=client["background"]()
msg=client["msg"]
print("SUITE",info["id"],"long")
def observe(name,turns,count,expect,repeat,sse=True):
    before=counters()
    reply=client["send"](port,info["id"],name,turns,count,rep=repeat,stream=sse)
    after=counters()
    print("MEASURE",name,repeat,*[b-a for a,b in zip(before,after)],reply["first_ms"],reply["wall_ms"],
          reply["request_sha256"],reply["digest"],reply["usage"]["prompt_tokens_details"]["cached_tokens"])
    assert reply["text"].strip()==expect and reply["finish"]=="stop"
    return reply["text"]
observe("canary",[msg(client["ARITH"])],64,"408",0,False)
for rep in (0,1):
    answer=observe("long",[msg(prompt)],32,"485217",rep)
    follow=[msg(prompt),dict(role="assistant",content=answer),msg("Repeat that code in reverse order. Give only the digits.")]
    observe("follow",follow,32,"712584",rep)
