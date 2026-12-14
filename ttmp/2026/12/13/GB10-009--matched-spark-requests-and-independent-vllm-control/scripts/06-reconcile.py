#!/usr/bin/env python3
"""Recompute both public comparisons. Do not require output equality across distinct engines."""
from collections import Counter,defaultdict
from pathlib import Path
import hashlib,json,re,statistics as s,sys,subprocess,runpy

here=Path(__file__).resolve().parent
sx=Path("/home/manuel/code/others/llms/inkling-2-mini-spark")
rev="8a4ed98b6b6d8e493adb569640194b4a36c5c4a2"
control=runpy.run_path(str(here/"../../GB10-004--exact-greedy-verification-for-native-inkling/scripts/21-verify.py"))
types=runpy.run_path(str(here/"../../GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/03-summary.py"))


def published(name):
    src=subprocess.check_output(["git","-C",str(sx),"show",rev+":results/"+name])
    rows=json.loads(src)["rows"]
    assert len(rows)==9 and all(r["usage"]["completion_tokens"]==160 for r in rows)
    print("PUBLISHED",name,hashlib.sha256(src).hexdigest(),"n",len(rows),"median",s.median(r["decode_tps"] for r in rows),
          "metadata matched_hashes",json.loads(src).get("matched_hashes"))
    return [r["output_sha256"] for r in rows]


def compare_stream(f,reference):
    cases,rows=control["read"](f)
    print("STREAM",f.name,"matched_published",sum(r["digest"]==h for r,h in zip(rows,reference)),
          "median",s.median(r["decode_tps"] for r in rows),"ttft_ms",s.median(r["ttft_ms"] for r in rows))
    counters=defaultdict(list)
    for l in f.read_text().splitlines():
        if l.startswith("COUNTERS "):
            _,name,rep,stats=l.split(" ",3)
            counters[name].append(json.loads(stats))
    for name,_ in cases:
        g=[r for r in rows if r["name"]==name]
        assert len(set(r["digest"] for r in g))==1
        print("CATEGORY",name,"n",len(g),"prompt",g[0]["usage"]["prompt_tokens"],"median",s.median(r["decode_tps"] for r in g),
              "digest",g[0]["digest"],"events",[r["events"] for r in g])
        if counters:
            assert len(counters[name])==3
            print("spec",counters[name][0],"repeats_equal",all(c==counters[name][0] for c in counters[name]))
        else:
            print("rounds",[r.get("rounds") for r in g])
    return rows


def compare_types(f):
    rows=types["read"](f)
    groups=defaultdict(list)
    for r in rows:
        groups[r["category"]].append(r)
    assert len(groups)==8 and all(len(g)==5 for g in groups.values())
    medians=[]
    for key,g in groups.items():
        v=dict(median_tps=s.median(r["published_rounding"] for r in g),
               med_tokens=s.median(r["usage"]["completion_tokens"] for r in g),
               total_tokens=sum(r["usage"]["completion_tokens"] for r in g),
               first_ms=s.median(r["times_ns"][0]*1e-6 for r in g))
        medians.append(v["median_tps"])
        print("TYPE",key,"median",v["median_tps"],"med_len",v["med_tokens"],"n",v["total_tokens"],"TTFT",v["first_ms"])
    print("ALL",f.name,"mean_of_medians",s.mean(medians),"n",sum(r["usage"]["completion_tokens"] for r in rows),
          "reasoning_chars",sum(r["reasoning_chars"] for r in rows),"finish",dict(Counter(r["finish"] for r in rows)))
    return rows


def agreement(x,y):
    prefix=next((i for i,(a,b) in enumerate(zip(x,y)) if a!=b),min(len(x),len(y)))
    return dict(prefix=prefix,equal=sum(a==b for a,b in zip(x,y)),overlap=min(len(x),len(y)),
                split_x=x[prefix:prefix+4],split_y=y[prefix:prefix+4])


def compare_boundary(path,claims):
    results=defaultdict(list)
    outputs={}
    prompts={}
    for line in path.read_text().splitlines():
        if line.startswith("POLICY "):
            mode=line.split()[1]
        if line.startswith("BORDER "):
            _,k,b,r,rounds,drafts,acc,secs,prefill,t=line.split(" ",9)
            t=json.loads(t)
            assert t==sorted(t) and len(t)==160
            first=2 if b=="hf" else 0
            results[mode,b,k].append((159e9/(t[-1]-t[first]),159e9/(t[-1]-t[0]),int(rounds),int(acc),float(secs)))
        if line.startswith("OUTPUT "):
            _,k,b,rep,ids=line.split(" ",4)
            sets=outputs.setdefault((b,k),json.loads(ids))
            assert sets==json.loads(ids),(mode,k,b,rep,agreement(sets,json.loads(ids)))
        if line.startswith("PROMPT "):
            _,k,b,ids=line.split(" ",3)
            assert prompts.setdefault((b,k),json.loads(ids))==json.loads(ids)
    assert len(results)==18
    print("All 54 generations agree across policies for each rendering. Timing is direct callback, excludes SSE.")
    print("mode boundary case rate_after_markers rate_after_first rounds accept verify_s")
    for key,vals in results.items():
        assert len(vals)==3
        print(*key,*[s.median(col) for col in zip(*vals)])
    for k,d in claims.items():
        assert len(d["generated"])==160
        assert d["prompt"]==prompts["hf",k]
        assert prompts["native",k]==d["prompt"]+d["generated"][:2]
        hf=outputs["hf",k]
        native=outputs["native",k]
        print("OPEN",k,d["generated"][:2],hf[:2])
        print("SAME_INPUT",k,"vllm_hf_to_lunatic_hf",agreement(d["generated"],hf))
        print("OFFSET",k,"vllm_hf_to_lunatic_native",agreement(d["generated"][2:],native))
        print("OFFSET",k,"lunatic_hf_to_lunatic_native",agreement(hf[2:],native))


def combined(f, stock):
    # Logs contain two separate server processes. Each checker uses one server's counters.
    from tempfile import TemporaryDirectory
    lines=f.read_text().splitlines(keepends=True)
    starts=[i for i,line in enumerate(lines) if line.startswith('START mode=')]
    assert len(starts)==2,starts
    with TemporaryDirectory(dir=here) as scratch:
        path=Path(scratch)/f.name
        path.write_text(''.join(lines[:starts[1]]))
        short=compare_stream(path,stock)
        path.write_text(''.join(lines[starts[1]:]))
        long=compare_types(path)
    if "rounds" in long[0]:
        print("SPEC", f.name, types["summary"](long))
    return short,long


if __name__=="__main__":
    stock=published("ab/stock.json")
    for key in ["dflash2/bench.json","dflash2/clean-copy/bench-warm.json","dflash2/clean-copy/bench-cold.json"]:
        assert published(key)==stock
    ref=here/"03-vllm.txt"
    v=compare_stream(ref,stock)
    assert [r["digest"] for r in v]==stock
    claims={l.split(" ",2)[1]:json.loads(l.split(" ",2)[2]) for l in ref.read_text().splitlines() if l.startswith("IDS ")}
    assert len(claims)==3
    vr=compare_types(ref)
    pr=compare_types((here/"../../GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/02-df2.txt").resolve())
    print("PRODUCTION minus vllm prompt lengths",dict(Counter(a["usage"]["prompt_tokens"]-b["usage"]["prompt_tokens"] for a,b in zip(pr,vr))))
    if len(sys.argv)>=2:
        compare_boundary(here/sys.argv[1],claims)
    if len(sys.argv)>=3:
        f=here/sys.argv[2]
        ms,mr=combined(f,stock)
        print("MATCHED minus vllm prompt lengths",dict(Counter(a["usage"]["prompt_tokens"]-b["usage"]["prompt_tokens"] for a,b in zip(mr,vr))))
        print("MATCHED same digests",sum(a["digest"]==b["digest"] for a,b in zip(mr,vr)))
        assert all(a["usage"]["prompt_tokens"]==b["usage"]["prompt_tokens"] for a,b in zip(mr,vr))
        for name in sys.argv[3:]:
            ps,pr=combined(here/name,stock)
            for rows,baseline in ((ps, ms),(pr, mr)):
                diff=[a["id"] if "id" in a else a["name"] for a,b in zip(rows,baseline)
                      if any(a[k]!=b[k] for k in ("digest","usage","finish"))]
                print(name,"vs",f.name,len(baseline),"different",diff)
                assert len(rows)==len(baseline) and not diff
