#!/usr/bin/env python3
"""Read exactly one Inkling ABBA log and reapply the registered benchmark reducers."""
from collections import defaultdict
import gzip
import hashlib
import json
from pathlib import Path
import re
import runpy
from statistics import mean, median
import sys
import tempfile

here=Path(__file__).resolve().parent
short=runpy.run_path("ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/21-verify.py")
types=runpy.run_path("ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/03-summary.py")
order=["serial","pair","pair","serial"]

def rates(task, observations):
    assert len(observations)==4
    a,b,c,d=observations
    print("RATE",task,"trials",*(round(x,5) for x in observations),
          "serial",round(mean([a,d]),5),"pair",round(mean([b,c]),5),
          "gain_pct",round(100*((b+c)/(a+d)-1),4),
          "gain_by_order_pct",round(100*(b/a-1),4),round(100*(c/d-1),4))

def direct(content):
    # First two calls are parity checks, next two the ordinary controls.
    assert content.count("5-prompt plain vs DFlash2 greedy summary: 5/5 exact")==2
    controls={}
    speed=defaultdict(list)
    for chunk in ("\n"+content).split("\nDIRECT ")[1:]:
        header,body=chunk.split("\n",1)
        label,*flags=header.split()
        if "--verify-parity" in flags:
            assert "5/5 exact" in body
            continue
        if "--iters" in flags:
            s,=re.findall(r"lunatic-local CUDA DFlash2 \(bs=8, 128 tok, prompt=\d+ tok\): decode = ([\d.]+)",body)
            assert order[len(speed["tg128"])]==label
            speed["tg128"].append(float(s))
            print("DIRECT",label,"tg128",s)
            continue
        n=int(flags[-1])
        assert flags[-2]=="--niah" and f"NIAH PASS=true | prefill {n} tok" in body
        records={}
        for role,pos,ids in re.findall(r"^(ANSWER|FOLLOW) pos=(\d+) ids=(\[.*\])$",body,re.M):
            assert role not in records
            records[role]=(int(pos),json.loads(ids))
        assert set(records)=={"ANSWER","FOLLOW"} and len(records["FOLLOW"][1])==128
        s,ac,drafted=re.search(r"Long-ctx \(\d+K\) \w+ tg128: ([\d.]+) tok/s .*?accept (\d+)/(\d+)",body).groups()
        print("NIAH",n,label,records["ANSWER"][0],records["FOLLOW"][0],records["ANSWER"][1],s,ac,drafted)
        if "--no-draft" in flags:
            assert n not in controls
            controls[n]=records
            continue
        assert order[len(speed[n])]==label
        assert controls[n]["ANSWER"][1]==records["ANSWER"][1]
        assert controls[n]["FOLLOW"]==records["FOLLOW"]
        speed[n].append(float(s))
    assert set(controls)=={8192,31744} and set(speed)=={"tg128",8192,31744}
    for k,v in speed.items():
        rates(k,v)

def http(content,control=None):
    prompts,baseline=short["read"](Path(short["here"])/"14-plain-control.txt")
    plain=types["read"]("02-plain.txt")
    samples=defaultdict(list)
    with tempfile.TemporaryDirectory(dir=here) as tmp:
        path=Path(tmp)/"trial.txt"
        if control is not None:
            data=gzip.decompress(control.read_bytes())
            print("CONTROL_SHA256_uncompressed",hashlib.sha256(data).hexdigest())
            _,tasks=data.decode().split("\nPLAIN_SHORT\n")
            brief,public=tasks.split("\nPLAIN_TYPES\n")
            public,_=public.split("\nCOMPLETE\n")
            path.write_text(brief+"\n")
            current,now=short["read"](path)
            assert current==prompts
            path.write_text(public+"\n")
            longer=types["read"](path)
            for label,old,new,fields in [("short",baseline,now,("name","rep")),("types",plain,longer,("id",))]:
                assert all(all(r[k]==s[k] for k in fields) for r,s in zip(old,new,strict=True))
                print("HISTORICAL",label,"same_digest",sum(r["digest"]==s["digest"] for r,s in zip(old,new)),"of",len(new))
            baseline,plain=now,longer
        blocks=content.split("\nHTTP ")[1:]
        assert len(blocks)==8
        for i,block in enumerate(blocks):
            header,body=block.split("\n",1)
            number,arm,task=header.split()
            assert int(number)==i//2+1 and order[i//2]==arm and task==("short","types")[i%2]
            segment,_=(body+"\n").split("\nENDHTTP "+header+"\n",1)
            path.write_text(segment+"\n")
            if task=="short":
                current,rows=short["read"](path)
                assert current==prompts
                for r,b in zip(rows,baseline,strict=True):
                    r["equal"]=all(r[k]==b[k] for k in ("name","rep","digest","finish","count"))
                    assert r["equal"], (arm,task,r["name"],r["rep"])
                info=short["stats"](rows)
                samples["short"].append(info["median"])
            else:
                rows=types["read"](path)
                groups=defaultdict(list)
                for r,b in zip(rows,plain,strict=True):
                    assert all(r[k]==b[k] for k in ("id","digest","usage","finish")), (arm,task,r["id"])
                    groups[r["category"]].append(r["published_rounding"])
                assert len(groups)==8 and all(len(v)==5 for v in groups.values())
                info=types["summary"](rows)
                medians={k:median(v) for k,v in groups.items()}
                samples["types"].append(mean(medians.values()))
                print("CATEGORIES",number,arm,json.dumps(medians))
                intervals=sum(r["usage"]["completion_tokens"]-1 for r in rows)
                samples["types_wall"].append(sum(r["usage"]["completion_tokens"] for r in rows)*1e9/sum(r["end_ns"] for r in rows))
                samples["types_decode"].append(intervals*1e9/sum(r["end_ns"]-r["times_ns"][0] for r in rows))
            print("HTTP",number,arm,task,len(rows),"equal",json.dumps(info))
    for k,v in samples.items():
        rates(k,v)

if __name__=="__main__":
    path=Path(sys.argv[1])
    b=path.read_bytes()
    if path.suffix==".gz":
        b=gzip.decompress(b)
    print("SHA256_uncompressed",hashlib.sha256(b).hexdigest())
    content=b.decode()
    direct(content)
    http(content,Path(sys.argv[2]) if len(sys.argv)>2 else None)
