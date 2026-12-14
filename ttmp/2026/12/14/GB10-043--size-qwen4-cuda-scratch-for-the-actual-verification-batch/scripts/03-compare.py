#!/usr/bin/env python3
"""Verify the allocation model and the full return vectors for each supported case."""
from pathlib import Path
import ast, sys
here=Path(__file__).resolve().parent
expected={}
for line in (here/"00-rows.txt").read_text().splitlines():
    if line[0].isdigit():
        b,chunk,w,m,forward,commit,taps,new,cap,logits,saved=map(int,line.split())
        expected[b,chunk,"old"]=(forward,commit,taps,256,saved)
        expected[b,chunk,"fixed"]=(new,new,cap,logits,saved)

def read(path):
    cases={}
    for line in Path(path).read_text().splitlines():
        if line.startswith("TRIAL "):
            _,variant,b,c=line.split()
            key=(int(b),int(c),variant)
            assert key not in cases
            result=cases[key]=dict(steps=[],answers={})
        if line.startswith("ALLOC "):
            b,c,target,commit,taps,cap,bytes_=map(int,line.split()[1:])
            assert key[:2]==(b,c) and "bytes" not in result
            assert (target,commit,taps,cap)==expected[key][:4]
            result["bytes"]=bytes_
        if line.startswith("CHECK "):
            _,active,w,p,j=line.split(" ",4)
            assert min(target,commit,taps)>=int(active)*int(w)
            result["steps"].append((int(active),int(w),int(p),ast.literal_eval(j)))
        if line.startswith("IDS "):
            _,n,j=line.split(" ",2)
            assert int(n) not in result["answers"]
            result["answers"][int(n)]=ast.literal_eval(j)
    assert len(cases)==9
    return cases

if __name__=="__main__":
    cases=read(sys.argv[1])
    for slots in (2,8,64):
        baseline=cases[slots,2048,"old"]
        sizes=[slots] if slots<64 else [5,9,16,32,64]
        assert list(baseline["answers"])==sizes
        assert [(a,w) for a,w,p,ids in baseline["steps"]]==[(a,w) for a in sizes for w in (8,16,8)]
        for chunk in (2048,64):
            r=cases[slots,chunk,"fixed"]
            assert r["steps"]==baseline["steps"] and r["answers"]==baseline["answers"]
            saving=baseline["bytes"]-r["bytes"]
            assert saving==expected[slots,chunk,"fixed"][4]
            print("SLOTS",slots,"CHUNK",chunk,"verification_bytes",baseline["bytes"],r["bytes"],
                  "saved",saving,"saved_MiB",saving/2**20,
                  "validated_rows",sum(a*w for a,w,p,ids in r["steps"]),
                  "returned_ids",sum(a*len(ids) for a,ids in r["answers"].items()))
