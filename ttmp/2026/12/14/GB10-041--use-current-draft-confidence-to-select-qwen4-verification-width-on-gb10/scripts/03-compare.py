#!/usr/bin/env python3
"""Compare a proposal or width trial to the shipping verifier and an ordinary cross-check."""
from pathlib import Path
from collections import Counter,defaultdict
import gzip,hashlib,runpy,sys
d=Path(__file__).resolve().parent
legacy=runpy.run_path("ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/scripts/04-compare.py")
api=legacy["api"]
counters=runpy.run_path(str(d/"01-check.py"))["counters"]
sizes={"cross":(5,128),"short":(16,1024),"long":(3,16384)}

def read(stream):
    runs={}
    suite=arm=None
    for line in stream:
        if line.startswith("TRIAL "):
            assert arm is None
            _,name,arm,mode=line.split()
            if suite is None:suite=name
            assert suite==name and arm not in runs
            assert mode==("trial" if arm.startswith("b") else "base")
            rows=runs[arm]=[]
        elif line.startswith("ENDTRIAL"):
            assert arm is not None
            arm=None
        elif arm is not None:
            api["add_case"](rows,line)
            if line.startswith("[spec] "):
                assert "spec" not in rows[-1]
                rows[-1]["spec"]=counters(line.strip())
    assert arm is None and suite in sizes
    assert list(runs)==(["ordinary","a1","b1"] if suite=="cross" else ["a1","b1","b2","a2"])
    for key,rows in runs.items():
        count,limit=sizes[suite]
        assert len(rows)==count and rows[0]["kind"]=="warmup" and rows[0]["limit"]==8
        assert all(r["limit"]==limit for r in rows[1:])
        for row in rows:
            if key=="ordinary" or row["rounds"]==0:
                assert not row["rounds"] and "spec" not in row
            else:
                n,rounds,drafted,acc,widths=row["spec"]
                assert (rounds,drafted,acc)==(row["rounds"],row["draft"],row["acc"])
                assert n==row["n"]+int(row["stop"]!=api["NO_STOP"])
                row["widths"]=Counter({i+1:v for i,v in enumerate(widths) if v})
    return suite,runs

def report(suite,runs):
    ref=runs[next(iter(runs))]
    mismatches=[]
    print("SUITE",suite,"reference",next(iter(runs)))
    groups=defaultdict(list)
    for key,rows in runs.items():
        for x,y in zip(ref,rows,strict=True):
            first=api["compare"](x,y)
            if first!=-1:
                mismatches.append((key,x["name"],first))
                print("DIFF",*mismatches[-1],"respective_n",x["n"],y["n"])
        print("RUN",key,"excluding_warmup",len(rows)-1,api["summarize"](rows[1:]))
        if key=="ordinary":continue
        for row in rows[1:]:
            for group in ("overall",row["kind"],row["name"]):
                groups[key[0],group].append(row)
    print("MISMATCHES",len(mismatches),"comparisons",(len(runs)-1)*len(ref),"including_warmup")
    for left in ("a1","a2"):
        if left not in runs:continue
        right="b"+left[1]
        x,y=(legacy["metrics"](runs[k][1:]) for k in (left,right))
        print("PAIR",left,right,"pct_wall",100*(y[0]/x[0]-1),"pct_loop",100*(y[1]/x[1]-1))
    print("UNITS arm name intervals_per_wall_s intervals_per_loop_s delivered_per_round ms_per_round rounds accepted drafted histogram")
    for (arm,name),rows in sorted(groups.items()):
        h=sum((r.get("widths",Counter()) for r in rows),Counter())
        print("POOL",arm,name,*[round(x,6) for x in legacy["metrics"](rows)],
              *(sum(r[k] for r in rows) for k in ("rounds","acc","draft")),dict(sorted(h.items())))
        if arm=="b":
            a,b=(legacy["metrics"](groups[k,name]) for k in ("a","b"))
            print("DELTA",name,"pct_wall",100*(b[0]/a[0]-1),"pct_loop",100*(b[1]/a[1]-1))
    return mismatches

def probe():
    source=(d/"01-probe.txt").read_text()
    def fixture(label,arm):
        part=source.split("POLICY "+label+"\n",1)[1].split("ENDPOLICY",1)[0]
        return "TRIAL cross "+arm+" "+("trial" if arm=="b1" else "base")+"\n"+part+"ENDTRIAL\n"
    example=fixture("ordinary","ordinary")+fixture("observed","a1")+fixture("observed","b1")
    suite,runs=read(example.splitlines())
    assert report(suite,runs)==[]
    runs["b1"][-1]["output"][7]+=1
    assert report(suite,runs)==[("b1","scenario_structured_jsonl",7)]
    for bad in (example.replace("ENDTRIAL","",1),example.replace("drafted=7 ","drafted=6 ",1)):
        assert bad!=example
        try:read(bad.splitlines())
        except AssertionError:pass
        else:raise AssertionError("accepted malformed panel")
    print("PASS real logs, injected divergence, incomplete arm, invalid drafted count")

if __name__=="__main__":
    if len(sys.argv)==1:probe()
    for path in map(Path,sys.argv[1:]):
        print("SHA",hashlib.sha256(path.read_bytes()).hexdigest(),path.name)
        with gzip.open(path,"rt") if path.suffix==".gz" else path.open() as stream:
            report(*read(stream))
