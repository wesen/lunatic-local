"""Matched Spark HTTP runs. Report per-application and pooled rates, preserving order and text drift."""
from collections import defaultdict
from pathlib import Path
from statistics import median,fmean
import gzip,sys,json,re,hashlib
def read(name):
    p=Path(name)
    b=p.read_bytes()
    if p.suffix==".gz":b=gzip.decompress(b)
    print("INPUT",p.name,hashlib.sha256(b).hexdigest())
    return b.decode()
def compare(s,partial=False,control="old50",candidate="merge50"):
    trials=defaultdict(list)
    arms=[control,candidate,candidate,control]
    for section in s.split("\nBENCH ")[1:]:
        head,body=section.split("\n",1)
        name,r,tree=head.split()
        if partial and "\nENDBENCH "+head not in body:continue
        assert "\nENDBENCH "+head in body
        old=trials[name]
        assert int(r)==len(old)+1 and arms[len(old)]==tree
        rows=[]
        for line in body.splitlines():
            if "REPLY {" not in line:continue
            x,_=json.JSONDecoder().raw_decode(line.split("REPLY ",1)[1])
            n=x["usage"]["completion_tokens"]
            t=x["event_ns"]
            assert sorted(t)==t and n>0
            if x["tps"] is not None:assert x["tps"]==(n-1)*1e9/(t[-1]-t[0])
            rows.append(x)
        assert len(rows)==11 and [row["name"] for row in rows[:2]]==["canary","warmup"]
        old.append(rows)
    if not partial:assert set(trials)=={"q4df","q4","dense","moe","flint","inkdf","ink"}
    for name,runs in trials.items():
        if partial and len(runs)!=4:continue
        assert len(runs)==4
        for group in zip(*runs,strict=True):
            assert len({(x["name"],x["rep"],x["request_sha256"]) for x in group})==1
        def key(r):
            return r["digest"],r["usage"]["completion_tokens"],r["finish"],r["reasoning_chars"]
        for i,j in [(0,3),(1,2),(0,1),(3,2)]:
            diff=[(a["name"],a["rep"]) for a,b in zip(runs[i],runs[j]) if key(a)!=key(b)]
            print("PARITY",name,i+1,j+1,"same",len(runs[i])-len(diff),"of",len(runs[i]),"diff",diff)
        samples=defaultdict(list)
        for i,rows in enumerate(runs):
            rows=rows[2:]
            assert len(rows)==9
            n=[r["usage"]["completion_tokens"] for r in rows]
            spans=[r["event_ns"][-1]-r["event_ns"][0] for r in rows]
            print("COUNTS",name,i+1,sum(n),"cached",sum(r["usage"].get("prompt_tokens_details",{}).get("cached_tokens",0) for r in rows))
            for kind in ("code","struct","prose"):
                data=[r["tps"] for r in rows if r["name"]==kind]
                assert len(data)==3
                samples[kind].append(median(data))
            samples["median"].append(median(r["tps"] for r in rows))
            samples["pooled"].append(sum(t-1 for t in n)*1e9/sum(spans))
            samples["wall"].append(sum(n)*1000/sum(r["wall_ms"] for r in rows))
            samples["first_ms"].append(median(r["first_ms"] for r in rows))
        for metric,rates in samples.items():
            a,b,c,d=rates
            print("RATE",name,metric,"old",fmean([a,d]),"new",fmean([b,c]),"pct",100*((b+c)/(a+d)-1),
                  "paired",100*(b/a-1),100*(c/d-1),"runs",*rates)
def prefetch(s):
    for mode in ("plain","draft"):
        trials=re.findall("^PREFETCH "+mode+r" ([01])\n(.*?)(?=^PREFETCH |\Z)",s,re.S|re.M)
        assert [i for i,_ in trials]==list("01101001")
        rates=[]
        for i,body in trials:
            t,=re.findall(r"decode = ([0-9.]+) tok/s",body)
            rates.append(float(t))
        off=[v for v,(i,b) in zip(rates,trials) if i=="0"]
        on=[v for v,(i,b) in zip(rates,trials) if i=="1"]
        print("PREFETCH",mode,"off",fmean(off),"on",fmean(on),"pct",100*(sum(on)/sum(off)-1),
              "paired",*[100*(b/a-1) for a,b in zip(off,on)],"rates",*rates)
def responses(s):
    pairs=defaultdict(list)
    for line in s.splitlines():
        if "RESPONSE {" in line:
            row,_=json.JSONDecoder().raw_decode(line.split("RESPONSE ",1)[1])
            pairs[row["family"],row["body"]["max_output_tokens"],row["body"]["reasoning"]["effort"]].append(row)
    assert len(pairs)==9
    for key,(a,b) in pairs.items():
        assert not a["stream"] and b["stream"] and a["body"]==b["body"]
        assert all(row["usage"]["output_tokens"]<=key[1] for row in [a,b])
        print("HTTP",*key,"status",a["status"],b["status"],"same",a["text"]==b["text"],
              "input",a["usage"]["input_tokens"],b["usage"]["input_tokens"],"generated",a["usage"]["output_tokens"],b["usage"]["output_tokens"])
if __name__=="__main__":
    compare(read(sys.argv[1]),"--partial" in sys.argv)
    if len(sys.argv)>2 and sys.argv[2]!="--partial":prefetch(read(sys.argv[2]))
    if len(sys.argv)>3:responses(read(sys.argv[3]))
