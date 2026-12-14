#!/usr/bin/env python3
"""Compare the candidate's integer seeds, first-occurrence predicate and selected IDs with P03."""
import numpy as np
import runpy,subprocess
from pathlib import Path
d=Path(__file__).resolve().parent
api=runpy.run_path(str(d/"01-choices.py"))
binary=d/".parse/test-select"
binary.parent.mkdir(exist_ok=True)
subprocess.run(["g++","-std=c++17","-Wall","-Wextra","-O2",str(d/"02-check.cpp"),"-o",str(binary)],check=True)
entry=np.dtype([("seed","<u8"),("position","<u8"),("scores","<f4",16),("ids","<i4",16),("seen","u1",16)])
assert entry.itemsize==160
for group,cases in api["read"](d/"00-record.txt").items():
    seq=[]
    for case in cases:
        if case["kind"]=="warmup":continue
        for i,kind,short,j,v,ids,seen,target,u in api["check"](case):
            seq.append((case["seed"],int(case["records"][i,0])+j,v,ids,seen,u))
    seed,step,v,ids,seen,u=api["table"](seq)
    record=np.empty(len(step),entry)
    record["seed"]=seed
    record["position"]=step
    record["scores"]=v
    record["ids"]=np.argsort(np.argsort(ids,axis=1),axis=1)
    record["seen"]=seen
    raw=subprocess.run([str(binary)],input=record.tobytes(),stdout=subprocess.PIPE,check=True).stdout
    data=np.frombuffer(raw,dtype=np.dtype([("u","<f4"),("rank","<i4")]))
    assert len(data)==len(seq) and np.array_equal(data["u"],u)
    expected=api["pick"](v-seen.astype(np.float32),ids,u,.6)
    actual=ids[np.arange(len(seq)),data["rank"]]
    wrong=np.flatnonzero(expected!=actual)
    print("CPU",group,"draws",len(seq),"matched",len(seq)-len(wrong),"different",len(wrong),"first",wrong[:5])
    assert not len(wrong)
