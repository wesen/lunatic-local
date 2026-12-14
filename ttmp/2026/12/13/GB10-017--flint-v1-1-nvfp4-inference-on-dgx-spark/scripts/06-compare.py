#!/usr/bin/env python3
"""Compare paired logits after a shared continuation, separate from free-running divergence."""
import json
import re
from pathlib import Path
from statistics import median
import sys

def common(a,b):
    return next((i for i,(x,y) in enumerate(zip(a,b)) if x!=y),min(len(a),len(b)))

def read(text):
    rows=[]
    gold={}
    parts={}
    free={}
    inputs={}
    for line in text.splitlines():
        if line.startswith("INPUT "):
            size,data=line[6:].split(" ",1)
            inputs[int(size)]=json.loads(data)
        elif line.startswith("GOLD "):
            _,i,token,_,gap,_=line.split(" ",5)
            gold[int(i)]=(int(token),float(gap))
        elif line.startswith("FORCED "):
            _,part,i,a,b,cos,rel,high,diff,delta,_=line.split(" ",10)
            i=int(i)
            assert i==len(rows) and gold[i][0]==int(b)
            assert int(part) not in parts
            rows.append((int(a),int(b),float(cos),float(rel),float(high),int(diff),float(delta)))
        elif line.startswith("ROWS "):
            _,part,seconds,ids=line.split(" ",3)
            ids=json.loads(ids)
            if not rows:
                assert int(part)==0 and ids==[gold[j][0] for j in range(16)]
                parts["ref"]=float(seconds),ids,None
            else:
                assert len(rows)==16 and ids==[x[0] for x in rows]
                parts[int(part)]=float(seconds),ids,rows
            rows=[]
        elif line.startswith("FREE "):
            _,kind,payload=line.split(" ",2)
            free[kind]=json.JSONDecoder().raw_decode(payload)[0]
    assert set(parts)=={"ref",0,1,256,511,512} and len(inputs[512])>0
    assert free["stepped"]==parts["ref"][1] and len(free["grouped"])==16
    return inputs,parts,gold,free

def main(path):
    lines=path.read_text()
    groups=re.split(r"(?m)^NO_GRAPH [01]\n",lines)
    assert len(groups)==3
    print(next(s for s in groups[0].splitlines() if s.startswith("prefill-vs-step parity")))
    results=[]
    for mode,b in zip(("graph","eager"),groups[1:],strict=True):
        inputs,parts,gold,free=read(b)
        results.append((inputs,parts,gold,free))
        x,y=free["stepped"],free["grouped"]
        print(mode,"free_common",common(x,y),"same_indices",sum(i==j for i,j in zip(x,y)), "n",len(x))
        for k,(elapsed,ids,data) in parts.items():
            if data is None:
                print(mode,k,elapsed)
                continue
            mismatches=[i for i,(a,c,*_) in enumerate(data) if a!=c]
            scores=[q for _,_,_,_,_,q,_ in data]
            print(mode,k,"prefill_s",elapsed,"argmax_changes",mismatches,"diff_total",sum(scores),
                  "min_cosine",min(d[2] for d in data),"median_relative",median(d[3] for d in data),
                  "max_relative",max(d[3] for d in data),"max_abs",max(d[4] for d in data))
            for i in mismatches:
                a,c,cos,rel,h,diff,delta=data[i]
                print("FLIP",mode,k,i,"stepped",c,"partitioned",a,"step_gap",gold[i][1],
                      "new_gap_vs_step",-delta,"max_abs",h)
            if k in (0,1):
                print("REPEAT",mode,k,"changed_scores",sum(scores))
            if k==512:
                assert common(x,y)==common(x,ids)
    a,b=results
    assert a[0]==b[0]
    for k in a[1]:
        print("GRAPH_EQUALS_EAGER",k,"ids",a[1][k][1]==b[1][k][1],"metrics",a[1][k][2]==b[1][k][2])
    print("FREE_EQUALS",a[3]==b[3])

if __name__=="__main__":
    main(Path(sys.argv[1]))
