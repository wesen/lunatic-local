#!/usr/bin/env python3
"""Validate the order and measured clock for each replay against the pinned workload."""
from collections import Counter,defaultdict
import hashlib,json,math,re,sys
from pathlib import Path

d=Path(__file__).resolve().parent
data=(d/"inputs.json").read_bytes()
assert hashlib.sha256(data).hexdigest()=="394ae5f1a969e366246367178eaffa8dd6b5e6c82434c8e2ae51506beb522f51"
dataset=json.loads(data)
fx=dataset["fixtures"]

def sha(a):
    return hashlib.sha256(a.encode()).hexdigest()

# Published single-Spark phase data in 218171ca, lines 223-229.
# Each row holds sample count, mean completion tokens, phase intervals/s and stops.
# The original 75-send workload is weighted by generated tokens, not by fixture.
reference = {
    "aime01": (5,985,238.0,5),
    "aime15": (5,65536,139.7,0),
    "aime30": (5,39223.6,163.8,5),
    "code": (15,4042.1,177.0,1),
    "story": (15,3897.7,82.0,5),
    "translation": (15,981.1,152.2,15),
    "structured": (15,4096,205.0,0),
}

def detail(rows,full):
    from statistics import mean, stdev
    groups=defaultdict(list)
    for row in rows:
        name=row["name"]
        group=fx[name]["category"]
        key="aime"+name[-2:] if group=="aime" else group
        if full and not fx[name]["thinking"]:
            assert row["reasoning_chars"]==0
        groups[key].append(row)
    if full:
        assert set(groups)==set(reference)
    t=sum(r["wall_ms"] for r in rows)/1000
    seconds=0
    print("PHASE group n stops mean_completion sd_completion mean_client_rate sd_client_rate pooled_client_rate seconds wall_share_pct ref_stops ref_mean_completion ref_mean_engine_rate")
    for key,(expected,ref_n,phase,ref_stops) in reference.items():
        if key not in groups:continue
        members=groups[key]
        n=len(members)
        if full:assert n==expected
        outputs=[r["usage"]["completion_tokens"] for r in members]
        rates=[(m-1)*1000/r["wall_ms"] for r,m in zip(members,outputs)]
        wall=sum(r["wall_ms"] for r in members)/1000
        pooled=(sum(outputs)-n)/wall
        stops=sum(r["finish"]=="stop" for r in members)
        print("PHASE",key,n,stops,*[round(x,5) for x in (mean(outputs),stdev(outputs) if n>1 else math.nan,
              mean(rates),stdev(rates) if n>1 else math.nan,pooled,wall,100*wall/t)],ref_stops,ref_n,phase)
        if full:
            seconds+=expected*(ref_n-1)/pooled
    # Change only relative group weights. Group speeds still use the client clock.
    if full:
        approximate=sum(n*(m-1) for n,m,_,_ in reference.values())
        print("PUBLIC_TOKEN_MIX_ESTIMATE",approximate,"seconds",seconds,"client_rate",approximate/seconds)
        print("PUBLIC_CORPUS",723902,5046.15,723902/5046.15)
        print("STOPS",sum(r["finish"]=="stop" for r in rows),"public",31)
    for key in sorted({r["name"] for r in rows}):
        subset=[r for r in rows if r["name"]==key]
        ns=[r["usage"]["completion_tokens"] for r in subset]
        wall=sum(r["wall_ms"] for r in subset)/1000
        print("FIXTURE",key,len(subset),sum(ns)-len(ns),round(wall,5),round((sum(ns)-len(ns))/wall,5),
              "completion_lengths",ns,"unique_hashes",len({r["digest"] for r in subset}))

def analyze(p):
    raw=p.read_text()
    lines=raw.splitlines()
    def one(pattern):
        x=[s for s in lines if s.startswith(pattern)]
        assert len(x)==1,(pattern,len(x))
        return x[0]
    _,rev,suite,mode,seed=one("PROFILE ").split()
    assert rev==dataset["rev"] and int(seed)==dataset["seed"]
    print("FILE",p.name,sha(raw),suite,mode)
    if suite=="corpus":
        expect=dataset["jobs"]
    else:
        names=dict(smoke=[dataset["saturation"],"long_decode_aime26_01"],
                   scenarios=[k for k in fx if k.startswith("scenario_")],
                   saturation=[dataset["saturation"]])[suite]
        expect=[[list(fx).index(k) if suite=="scenarios" else i,k,int(seed)] for i,k in enumerate(names)]
    sends=[s.split(" ",7) for s in lines if s.startswith("SEND ")]
    rows=[json.loads(s[6:]) for s in lines if s.startswith("REPLY ")]
    assert len(sends)==len(rows)==len(expect)+1
    assert rows[0]["name"]==dataset["warmup"] and rows[0]["text"].strip()=="42"
    stat=defaultdict(list)
    for index,((order,name,sd),send,r) in enumerate(zip(expect,sends[1:],rows[1:])):
        _,i,o,n,seed_s,cap,group,j=send
        f=fx[name]
        assert int(i)==r["rep"]==index and int(o)==order and n==name==r["name"]
        assert int(seed_s)==sd and int(cap)==r["limit"]==dict(smoke=128,saturation=8192).get(suite,f["max_tokens"])
        assert group==f["category"] and not r["stream"]
        kw=json.loads(j)
        assert kw["seed"]==sd and kw["chat_template_kwargs"]["enable_thinking"]==f["thinking"]
        if mode!="greedy":
            assert tuple(kw[k] for k in ("temperature","top_k","top_p","min_p"))==(.6,20,.95,0)
        if mode=="penalty":assert kw["presence_penalty"]==1 and kw["frequency_penalty"]==0
        assert r["history_sha256"]==sha(json.dumps(f["messages"],sort_keys=True))
        u=r["usage"]
        assert u["prompt_tokens_details"]["cached_tokens"]==0
        assert u["total_tokens"]==u["prompt_tokens"]+u["completion_tokens"]
        assert r["finish"] in ("stop","length")
        assert math.isclose(r["wall_tps"],u["completion_tokens"]*1000/r["wall_ms"])
        for k in (group,"all"):
            stat[k].append(r)
        if name==dataset["saturation"]:
            fields=r["text"].strip().splitlines()
            parsed=0
            for x in fields:
                try: parsed+=isinstance(json.loads(x),dict)
                except ValueError:pass
            print("JSONL",index,"complete_objects",parsed,"lines",len(fields),"stop",r["finish"])
        if group=="aime":
            answers=re.findall(r"\\boxed\s*\{\s*(\d+)\s*\}",r["text"])
            answer=answers[-1] if answers else None
            gold=f["oracle"]["answer"]
            print("AIME",index,name,sd,answer,gold,answer is not None and int(answer)==int(gold),r["finish"])
    summary=one("SUMMARY ")
    x=re.fullmatch(r"SUMMARY requests (\d+) totals (\[.*\]) elapsed ([\d.]+) throughput ([\d.]+)",summary)
    assert x and int(x[1])==len(expect)
    print("category requests prompt output decode response_s decode_per_response_s length_finishes reasoning_chars")
    for k,items in stat.items():
        prompt=sum(r["usage"]["prompt_tokens"] for r in items)
        output=sum(r["usage"]["completion_tokens"] for r in items)
        decode=output-len(items)
        wall=sum(r["wall_ms"] for r in items)/1000
        print(k,len(items),prompt,output,decode,round(wall,6),round(decode/wall,6),
              sum(r["finish"]=="length" for r in items),sum(r["reasoning_chars"] for r in items))
        if k=="all":
            assert [prompt,output,decode]==json.loads(x[2])
            assert 0 < wall <= float(x[3])
            assert math.isclose(decode/float(x[3]),float(x[4]))
            if suite=="corpus":print("DELTA_PROMPT_VS_NINFER",prompt-15715)
    print(summary)
    if suite=="corpus":detail(rows[1:],True)

for name in sys.argv[1:]:
    analyze(Path(name))
