#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
while ! test -e gb61-deploy.rc;do sleep 1;done
test "$(cat gb61-deploy.rc)" = 0
python3 -u "$d/01-matrix.py" http://192.168.0.93:18672
cd "$d"
python3 - <<'PY'
import json,urllib.request
base="http://192.168.0.93:18672/v1/"
def request(api,body):
    r=urllib.request.Request(base+api,json.dumps(dict(model="q4",**body)).encode(),{"Content-Type":"application/json"})
    return json.load(urllib.request.urlopen(r,timeout=120))
body=dict(input="I was charged twice.",questions=[dict(type="predicate",name="refund",instructions="Is a duplicate payment mentioned?")])
for i in range(2):
    result=request("decisions",body)
    print("SCORE",result)
    if i:assert result["answers"]==prior and result["usage"]["input_tokens_details"]["cached_tokens"]>0
    prior=result["answers"]
for seed in [31,31,72]:
    x=request("chat/completions",dict(messages=[dict(role="user",content="Write a short sentence about a mountain.")],seed=seed,temperature=0.9,max_tokens=24,reasoning_effort="none"))
    print("SAMPLE",seed,x["usage"],x["choices"][0]["message"]["content"])
PY
