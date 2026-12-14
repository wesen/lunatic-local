"""Compare public saturation requests without assuming the two engines emit identical text."""
from decimal import Decimal
from pathlib import Path
from collections import Counter,defaultdict
from statistics import fmean
import gzip,hashlib,json,re,subprocess,sys,tempfile
here=Path(__file__).resolve().parent
reduce=next((here.parents[2]/"13").glob("GB10-022--*/scripts/07-reduce.py"))

def reject(value):
    raise ValueError(value)
def quality(text):
    rows=[]
    lines=text.splitlines()
    failures=[]
    for i,line in enumerate(lines):
        try:
            row=json.loads(line,parse_float=Decimal,parse_constant=reject)
            if not isinstance(row,dict):raise ValueError("not an object")
        except ValueError:
            failures.append(i+1)
            continue
        rows.append((i+1,row))
    fields=set("id model prompt_tokens completion_tokens decode_tok_s mtp_acceptance status tags".split())
    checks=Counter()
    for i,r in rows:
        checks["fields"]+=set(r)==fields
        checks["id"]+=r.get("id")==f"RUN-{i:04d}"
        checks["model"]+=r.get("model")==("synthetic-model-a" if i%2 else "synthetic-model-b")
        checks["tags"]+=r.get("tags")==["synthetic","fixture"]
        checks["ok"]+=r.get("status")=="ok"
        checks["warn"]+=r.get("status")=="warn"
    print("JSON",len(rows),"of",len(lines),"invalid",failures,"checks",dict(checks))
    for k in ["prompt_tokens","completion_tokens","decode_tok_s","mtp_acceptance"]:
        numbers=[r.get(k) for _,r in rows]
        if not all(type(v) in (int,Decimal) for v in numbers):
            print("NONNUMERIC",k)
            continue
        deltas=Counter(b-a for a,b in zip(numbers,numbers[1:]))
        print("DELTA",k,"different",len(deltas),"common",deltas.most_common(3))
    return len(rows)

def read(p):
    return (gzip.open if p.suffix==".gz" else open)(p,"rt").read()
def split(raw):
    parts=raw.split("\nTRIAL ")[1:]
    assert len(parts)==4
    for k,part in zip(("a1","b1","b2","a2"),parts):
        h,body=part.split("\n",1)
        trial,engine=h.split()
        assert trial==k
        yield k,engine,body

def compare(*paths):
    if len(paths)==1:
        trials=list(split(read(paths[0])))
        assert [e=="ninfer" for _,e,_ in trials]==[True,False,False,True]
    else:
        assert len(paths)==2
        trials=[("initial","ninfer",read(paths[0]))]+[(k,e,b) for k,e,b in split(read(paths[1])) if k.startswith("b")]
    rates=defaultdict(list)
    digests=defaultdict(set)
    requests=set()
    with tempfile.TemporaryDirectory(dir=here) as tmp:
        for k,engine,body in trials:
            p=Path(tmp)/(k+".txt")
            p.write_text(body)
            summary=subprocess.check_output([sys.executable,str(reduce),str(p)],text=True)
            print("SUMMARY",engine,k,summary.splitlines()[-1])
            reply=[json.loads(line[6:]) for line in body.splitlines() if line.startswith("REPLY ")]
            assert len(reply)==2
            x=reply[1]
            assert (x["usage"]["completion_tokens"],x["usage"]["prompt_tokens"],x["limit"],x["finish"])==(8192,150,8192,"length")
            requests.add((x["request_sha256"],x["history_sha256"]))
            digests[engine].add(x["digest"])
            objects=quality(x["text"])
            if engine=="ninfer":
                row=[json.loads(line[4:]) for line in body.splitlines() if line.startswith("OBS ")][-1]
                spec=row["speculative"]
                rounds,draft,acc=(spec[k] for k in ("rounds","drafted_tokens","accepted_tokens"))
                assert sum(spec["accepted_per_position"])==acc and sum(spec["attempted_per_position"])==draft
                seconds=row["timings_seconds"]["decode"]
                assert len(row["result"]["generated_token_ids"])==8192
                print("INTERNAL",spec,"TTFT",row["timings_seconds"]["ttft"])
            else:
                [(rounds,draft,acc,ms)]=re.findall(r"\[spec\] out=8192 rounds=(\d+) drafted=(\d+) accepted=(\d+) .*?v_ms=([0-9.]+)",body)
                rounds,draft,acc=map(int,(rounds,draft,acc))
                seconds=float(ms)/1000
            tps=float(summary.split("throughput ")[-1])
            print("OBS",engine,k,"digest",x["digest"],"rate",tps,"rounds",rounds,"draft",draft,"accepted",acc,
                  "per_round",8191/rounds,"ms_per_round",seconds*1000/rounds,"objects_per_s",objects*tps/8191)
            rates[engine].append(tps)
    assert len(requests)==1 and len(rates)==2
    print("REQUEST",requests.pop(),"distinct answers",{e:len(v) for e,v in digests.items()})
    a,b=rates.values()
    x,y=map(fmean,(a,b))
    print("RESULT",*rates,x,y,"pct",100*(y/x-1),"vs_published_ninfer_pct",100*(x/(8191/32.72)-1))
    if len(a)==2:print("PAIRED",*[100*(v/u-1) for u,v in zip(a,b,strict=True)])

if __name__=="__main__":
    compare(*map(Path,sys.argv[1:]))
