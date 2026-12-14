#!/usr/bin/env python3
"""Bitwise compare row 0 of each tensor against single-token execution."""
from pathlib import Path
import sys, hashlib, csv, struct
def tensors(file):
    with file.open('rb') as f:
        while line:=f.readline():
            visit,stage,n=line.decode().strip().split()
            block=f.read(int(n)*2)
            assert len(block)==int(n)*2
            yield (visit,stage),block
def bfloat16(b):
    return struct.unpack("<f",b"\0\0"+b)[0]
def differences(a,b):
    if a==b:
        return 0,'','','',0
    diffs=[i for i in range(0,len(a),2) if a[i:i+2]!=b[i:i+2]]
    j=diffs[0]
    return len(diffs),j//2,bfloat16(a[j:j+2]),bfloat16(b[j:j+2]),max(abs(bfloat16(a[i:i+2])-bfloat16(b[i:i+2])) for i in diffs)
root=Path(sys.argv[1])
ref=dict(tensors(root/"rows-00.dat"))
assert len(ref)==6*48+1
w=csv.writer(sys.stdout,lineterminator="\n")
w.writerow(["width","visit","tensor","n","unequal","first_index","plain","verifier","max_abs","sha256"])
for path in sorted(root.glob("rows-*.dat")):
    width=int(path.stem.split("-")[-1])
    test=dict(tensors(path))
    assert ref.keys()==test.keys()
    for k,b in test.items():
        a=ref[k]
        assert len(a)==len(b)
        w.writerow([width,*k,len(a)//2,*differences(a,b),hashlib.sha256(b).hexdigest()])
