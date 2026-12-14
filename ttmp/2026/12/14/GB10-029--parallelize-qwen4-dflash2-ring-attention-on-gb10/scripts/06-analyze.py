#!/usr/bin/env python3
"""Check byte-identical requests and responses across two independent server builds in ABBA order."""
import hashlib,json,re,statistics,subprocess,sys,tempfile
from pathlib import Path
here=Path(__file__).resolve().parent
reducer=here.parents[2]/"13"/"GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload"/"scripts/07-reduce.py"
def compare(p):
    raw=p.read_bytes()
    print("TRACE",p.name,hashlib.sha256(raw).hexdigest())
    parts=raw.decode().split("\nTRIAL ")[1:]
    assert len(parts)==4
    digests=set()
    rates=dict(a=[],b=[])
    builds={}
    with tempfile.TemporaryDirectory(dir=here) as tmp:
        for part,key in zip(parts,["a1","b1","b2","a2"]):
            header,body=part.split("\n",1)
            trial,tree=header.split()
            assert trial==key
            path=Path(tmp)/(trial+".txt")
            path.write_text(body)
            report=subprocess.check_output([sys.executable,str(reducer),str(path)],text=True)
            print(report.rstrip())
            replies=[json.loads(line[6:]) for line in body.splitlines() if line.startswith("REPLY ")]
            assert len(replies)==2
            r=replies[1]
            assert r["usage"]["completion_tokens"]==8192 and r["usage"]["prompt_tokens"]==150
            assert r["finish"]=="length" and r["reasoning_chars"]==0
            digests.add((r["request_sha256"],r["digest"]))
            binary=re.search(r"^([a-f0-9]{64})  "+re.escape(tree)+"/target/release/lunatic-local$",body,re.M)[1]
            assert builds.setdefault(trial[0],binary)==binary
            cpu=[list(map(int,l.split()[1:])) for l in body.splitlines() if l.startswith("cpu ")]
            assert len(cpu)==2
            delta=[b-a for a,b in zip(*cpu)]
            busy=100*(1-(delta[3]+delta[4])/sum(delta[:8]))
            rate=float(report.split("throughput ")[-1])
            print("RUN",key,tree,binary,"tps",rate,"cpu_busy",round(busy,3))
            rates[trial[0]].append(rate)
    assert len(digests)==1 and len(set(builds.values()))==2
    a,b=map(statistics.median,[rates["a"],rates["b"]])
    print("REQUEST_AND_ANSWER",digests.pop())
    print("RESULT",a,b,"gain_pct",(b/a-1)*100,"paired_ratios",[y/x for x,y in zip(rates["a"],rates["b"])],
        "vs_published_wave_pct",(b/(8191/32.72)-1)*100)
for filename in sys.argv[1:]:compare(Path(filename))
