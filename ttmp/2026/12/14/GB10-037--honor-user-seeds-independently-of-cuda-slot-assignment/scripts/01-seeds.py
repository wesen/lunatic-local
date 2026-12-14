#!/usr/bin/env python3
"""Matched simultaneous arrivals with actual slot assignment recorded by the server."""
from concurrent.futures import ThreadPoolExecutor
import http.client
import json
import runpy
import sys
from threading import Barrier
import time

port, source = int(sys.argv[1]),sys.argv[2]
c=runpy.run_path(source)
a=("code",37)
b=("code",2**64-1)
d=("prose",0)
waves=[(a,),(b,),(d,),(a,a),(a,b),(b,a),(a,d),(d,a),(a,)]
if port==0:
    print("PROBE",len(waves),sum(map(len,waves)),len(set(r for pair in waves for r in pair)))
    raise SystemExit(0)
conn=http.client.HTTPConnection("127.0.0.1",port,timeout=120)
conn.request("GET","/v1/models")
model=json.loads(conn.getresponse().read())["data"][0]["id"]
conn.close()
print("SUITE",model,"seeds")

class Start:
    def __init__(self,barrier,index):
        self.barrier=barrier
        self.index=index

    def wait(self):
        self.barrier.wait()
        # Half the 2-ms poll period in drain_generation_queue. Verify actual order from ADMIT.
        if self.index:
            time.sleep(.001)

def ask(r,i,index,barrier):
    kind,seed=r
    return c["send"](port,model,kind+"-"+str(seed),[c["msg"](c["CASES"][kind])],64,i,False,
                     Start(barrier,index),temperature=.6,top_p=.95,min_p=0.,top_k=20,seed=seed)

with ThreadPoolExecutor(max_workers=2) as pool:
    for i,w in enumerate(waves):
        print("WAVE",i,*(r[1] for r in w),flush=True)
        barrier=Barrier(len(w),timeout=5)
        fs=[pool.submit(ask,r,i,index,barrier) for index,r in enumerate(w)]
        rows=[f.result() for f in fs]
        assert len(rows)==len(w)
        print("ENDWAVE",i,flush=True)
