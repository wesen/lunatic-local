"""Measure exact agreement with the ordinary worker and keep same-request timing denominators."""
import gzip,hashlib,json,sys,statistics
from pathlib import Path

def read(path):
    buf=path.read_bytes()
    print("SOURCE",path.name,hashlib.sha256(buf).hexdigest())
    text=gzip.decompress(buf).decode() if path.suffix==".gz" else buf.decode()
    sections={}
    for part in text.split("\nSTART ")[1:]:
        head,body=part.split("\n",1)
        side,slots,variant,mode=head.split()
        assert int(slots)==(1 if side=="ref" else 2) and "FINISH "+head+"\n" in body
        key=(side,variant,mode)
        assert key not in sections
        sections[key]=body.splitlines()
    return sections

def analyze(sections, length=128):
    expect=[("ref","base",m) for m in ("greedy","sampled")]+[
        (side,arm,m) for side,arms in [("forward",("base","both")),("swapped",("both","base"))]
        for arm in arms for m in ("greedy","draft","sampled")]
    assert list(sections)==expect
    inputs,ref,clock,answers={},{},{},{}
    for (side,arm,mode),lines in sections.items():
        rows={}
        seen=[]
        worker=[]
        for line in lines:
            if line.startswith("WORKER "):
                worker.append(line)
            if line.startswith("INPUT "):
                _,name,text=line.split(" ",2)
                seen.append(name)
                ids=json.loads(text)
                assert ids and inputs.setdefault(name,ids)==ids
            if line.startswith("RESULT "):
                _,pair,name,slot,rounds,pf,sec,text=line.split(" ",7)
                ids=json.loads(text)
                assert len(ids)==length and name in inputs and float(sec)>0
                rows.setdefault(pair,[]).append((name,int(slot),int(rounds),float(pf),float(sec),ids))
        assert len(seen)==15 and seen==list(inputs)
        assert len(worker)==1 and ("slots="+("1" if side=="ref" else "2")+" ") in worker[0]
        assert ("draft=true" in worker[0])==(mode=="draft")
        if side=="ref":
            assert list(rows)==["native"] and [r[0] for r in rows["native"]]==seen
            for name,slot,rounds,pf,sec,ids in rows["native"]:
                assert slot==0 and rounds==0
                ref[mode,name]=ids
            continue
        assert list(rows)==["pair"+str(i) for i in range(8)]
        matched=0
        bad=set()
        steps=[]
        swap=0
        for i,(pair,group) in enumerate(rows.items()):
            assert [x[0] for x in group]==[seen[2*i],seen[(2*i+1)%len(seen)]]
            assert [x[1] for x in group]==([0,1] if side=="forward" else [1,0])
            assert group[0][2:5]==group[1][2:5]
            assert (group[0][2]>0)==(mode=="draft")
            steps.append(group[0][4])
            for name,slot,rounds,pf,sec,ids in group:
                control=ref["sampled" if mode=="sampled" else "greedy",name]
                if ids==control:
                    matched+=1
                else:
                    bad.add(name)
                    k=next(i for i,(a,b) in enumerate(zip(ids,control)) if a!=b)
                    print("DIFF",side,arm,mode,pair,name,k,"ref",control[k],"got",ids[k])
                k=arm,mode,pair,name
                if side=="swapped":
                    if answers[k]!=ids:
                        print("SWAP_DIFF",arm,mode,pair,name)
                        swap+=1
                else:
                    answers[k]=ids
        n=len(steps)*2
        clock[side,arm,mode]=sum(steps)
        print("ARM",side,arm,mode,"match",matched,n,"distinct_all",len(inputs)-len(bad),
              "swap_diff",swap,"intervals",n*(length-1),"seconds",sum(steps),"aggregate",n*(length-1)/sum(steps))
    for mode in ("greedy","draft","sampled"):
        times=[[clock[side,arm,mode] for side in ("forward","swapped")] for arm in ("base","both")]
        x,y=times
        print("POOLED",mode,"intervals_per_arm",32*(length-1),"base",32*(length-1)/sum(x),
              "candidate",32*(length-1)/sum(y),"pct",100*(sum(x)/sum(y)-1),"pairs",*[100*(a/b-1) for a,b in zip(x,y)])
if __name__=="__main__":
    analyze(read(Path(sys.argv[1])))
