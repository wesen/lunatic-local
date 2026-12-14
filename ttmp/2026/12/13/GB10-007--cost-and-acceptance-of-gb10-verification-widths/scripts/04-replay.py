#!/usr/bin/env python3
"""Evaluate width policies on complete single-token traces. Times are estimates, not live results.
The simulation keeps widths 1..8 and excludes suffix extensions and early termination.
"""
from pathlib import Path
from collections import Counter, defaultdict
import json, re, hashlib, statistics as stats, sys, math

here=Path(__file__).resolve().parent


def read(source):
    traces={}
    ctrl=here.parents[1]/"GB10-004--exact-greedy-verification-for-native-inkling/scripts/14-plain-control.txt"
    ref={r["name"]:r["digest"] for line in ctrl.read_text().splitlines() if line.startswith("ROW ") and (r:=json.loads(line[4:]))}
    for line in source.read_text().splitlines():
        name=line.split(" ",1)[0]
        if name not in ("CASE","COST","TRACE","TRUTH","CHECK","DECODED"):
            continue
        _,k,s=line.split(" ",2)
        if name=="CASE":
            n,prompt=s.split(" ",1)
            traces[k]=d=dict(prompt=json.loads(prompt),n=int(n),trace=[])
        d=traces[k]
        if name=="TRACE":
            j,g,c,ids=re.fullmatch(r"(\d+) (\[.*?\]) (\[.*?\]) (\[.*?\])",s).groups()
            assert int(j)==len(d["trace"])
            g,c,ids=map(json.loads,(g,c,ids))
            assert (len(g),len(c),len(ids))==(8,7,112)
            assert all(x in ids[16*j:16*j+16] for j,x in enumerate(g[1:]))
            assert all(math.isfinite(x) and 0<=x<=1 for x in c)
            d["trace"].append((g,c,ids))
        if name=="TRUTH":
            d["truth"]=json.loads(s)
            assert len(d["truth"])==d["n"]==len(d["trace"])+1
            assert d["truth"][:-1]==[g[0] for g,c,ids in d["trace"]]
        if name=="COST":
            d["cost"]=json.loads(s)[:8]
        if name=="CHECK":
            d["check"]=list(map(float,s.split()))
        if name=="DECODED":
            if k in ref:
                # These 160-token streams did not switch channels. The client hashes reasoning + NUL + content.
                assert hashlib.sha256(("\0"+json.loads(s)).encode()).hexdigest()==ref[k], k
            d["done"]=True
    assert all(d["done"] for d in traces.values())
    return traces


def progress(d,i,topk=False):
    g,c,ids=d["trace"][i]
    n=1
    for j,t in enumerate(d["truth"][i+1:i+8]):
        if (t not in ids[16*j:16*j+16]) if topk else (t!=g[j+1]):
            break
        n+=1
    return min(n,len(d["trace"])-i)


def best_cost(d,cost,topk=False):
    # A clairvoyant reference. It may choose where to end an accepted prefix
    # to reach a better future proposal. It may also choose width one.
    n=len(d["trace"])
    times=[0.0]*(n+1)
    steps=[0]*(n+1)
    for i in reversed(range(n)):
        limit=progress(d,i,topk)
        times[i],steps[i]=min((cost[w-1]+times[i+w],1+steps[i+w]) for w in range(1,limit+1))
    return n*1000/times[0],steps[0]


def simulate(d,cost,policy):
    n=len(d["trace"])
    nkept,seen=[0.0]*10,[0.0]*10
    i=elapsed=steps=0
    hist=Counter()
    while i<n:
        g,c,_=d["trace"][i]
        maximum=min(n-i,8)
        if isinstance(policy,int):
            w=min(policy,maximum)
        elif policy=="greedy":
            w=progress(d,i)
        else:
            survive=total=1.0
            rates=[1/cost[0]]
            for j,p in enumerate(c[:maximum-1]):
                b=min(int(p*10),9)
                if policy=="cal":
                    p=(nkept[b]+3.5*p)/(seen[b]+3.5)
                elif policy=="flat":
                    p=1.0
                elif policy!="raw":
                    raise ValueError(policy)
                survive*=p
                total+=survive
                rates.append(total/cost[j+1])
            w=1+rates.index(max(rates))
        emitted=min(progress(d,i),w)
        hist[w]+=1
        elapsed+=cost[w-1]
        steps+=1
        for j,p in enumerate(c[:min(w-1,emitted)]):
            b=min(int(p*10),9)
            seen[b]+=1
            nkept[b]+=int(j<emitted-1)
            if seen[b]>64:
                seen[b]*=.5
                nkept[b]*=.5
        i+=emitted
    return n*1000/elapsed,steps,sorted(hist.items())


def report(traces,cost):
    print("width_ms",cost)
    print("case n observed_live_rounds simulated_tokens_per_s cal raw w2 w3 w4 w5 w6 w7 w8 perfect_first_failure best_path perfect_top16 best_path_rounds")
    for k,d in traces.items():
        n=len(d["trace"])
        best,steps=best_cost(d,cost)
        best16,_=best_cost(d,cost,True)
        rates=[simulate(d,cost,p)[0] for p in ("cal","raw",2,3,4,5,6,7,8,"greedy")]
        print(k,n,int(d["check"][0]),*[round(x,3) for x in rates+[best,best16]],steps)
    print("case first_position_hits conditional_kept_by_depth max_width_progress_sum")
    bins=defaultdict(list)
    for k,d in traces.items():
        matched=[]
        for i,(g,c,ids) in enumerate(d["trace"]):
            ok=[]
            for j,t in enumerate(d["truth"][i+1:i+8]):
                ok.append(g[j+1]==t)
                bins[min(int(c[j]*10),9)].append((c[j],float(ok[-1])))
                if not ok[-1]:
                    break
            matched.append(sum(ok))
        print(k,*[sum(x>=j for x in matched) for j in range(1,8)],sum(progress(d,i) for i in range(len(matched))))
    print("bin n mean_confidence empirical_fraction_given_reached")
    for k,v in sorted(bins.items()):
        print(k,len(v),*[round(stats.mean(x),6) for x in zip(*v)])


if __name__=="__main__":
    costs=[float(l.split()[2]) for l in (here/"02-costs.txt").read_text().splitlines() if l.split()[0] in list("2345678")]
    assert len(costs)==7
    control=None
    for p in sys.argv[1:] or ["03-fp8.txt","03-bf16.txt"]:
        print("TRACE",p)
        traces=read(here/p)
        identities={k:(d["prompt"],d["truth"]) for k,d in traces.items()}
        if control is None:
            control=identities
        assert identities==control
        # No width-one sample in this five-request trace. Use the measured graph-warmup timing.
        report(traces,[traces["code"]["cost"][0],*costs])
