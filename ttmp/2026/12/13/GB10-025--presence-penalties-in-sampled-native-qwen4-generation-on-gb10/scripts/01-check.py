#!/usr/bin/env python3
"""Change just the presence term between requests, including when reusing CUDA graphs."""
from pathlib import Path
import http.client
import json
import runpy
import sys

here = Path(__file__).resolve().parent
client = runpy.run_path(str(here.parents[1]/"GB10-011--gb10-validation-across-cuda-model-families"/"scripts/07-stream.py"))
port, expected = int(sys.argv[1]), sys.argv[2]
if port == 0:
    print(client["CASES"]["struct"], expected)
    sys.exit()
conn = http.client.HTTPConnection("127.0.0.1",port)
conn.request("GET","/v1/models")
model = json.loads(conn.getresponse().read())["data"][0]["id"]
conn.close()
digests = {}
for i, p in enumerate([None,1.0,-1.0,0.0,1.0]):
    extra = {} if p is None else dict(presence_penalty=p)
    row = client["send"](port,model,"presence-"+str(p),[client["msg"](client["CASES"]["struct"])],
        128,rep=i,temperature=0.6,top_p=0.95,top_k=20,min_p=0,seed=7632647173703958409,**extra)
    print("CONTROL",i,p,row["digest"],round(row["tps"] or 0,3))
    if p in digests:
        assert row["digest"] == digests[p]
    digests[p] = row["digest"]
assert digests[None] == digests[0.0]
n = len(set(digests.values()))
print("DISTINCT",n)
assert n == {"before":1,"after":3}[expected]
