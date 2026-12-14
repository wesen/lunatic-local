#!/usr/bin/env python3
"""Reduce elapsed time by task and solve the rate needed for one group to close the whole gap."""
from collections import Counter
from pathlib import Path
from statistics import median
import json
import re

here=Path(__file__).resolve().parent
def parse(path):
    records=[json.loads(line[6:]) for line in path.read_text().splitlines() if line.startswith("REPLY ")]
    summary,=[s for s in path.read_text().splitlines() if s.startswith("SUMMARY ")]
    assert len(records)==76 and records[0]["rep"]==-1
    ref=json.loads((here/"inputs.json").read_text())["fixtures"]
    counts=Counter()
    secs=Counter()
    quality=Counter()
    for index,r in enumerate(records[1:]):
        assert index==r["rep"]
        name=r["name"]
        spec=ref[name]
        k=spec["category"]
        if k=="aime":
            k+=name[-2:]
            answers=re.findall(r"\\boxed\s*\{\s*(\d+)\s*\}",r["text"])
            if answers:
                quality["numeric_box"]+=1
                quality["correct"]+=int(int(answers[-1])==int(spec["oracle"]["answer"]))
            else:
                quality["no_numeric_box"]+=1
            quality["stop"]+=int(r["finish"]=="stop")
        counts[k]+=r["usage"]["completion_tokens"]-1
        secs[k]+=r["wall_ms"]/1000
    assert len(counts)==7
    elapsed=float(summary.split(" elapsed ")[1].split()[0])
    rate=float(summary.split(" throughput ")[1])
    assert elapsed>=sum(secs.values()) and rate==sum(counts.values())/elapsed
    return counts,secs,elapsed,quality

def budgets(counts,secs,elapsed):
    intervals=sum(counts.values())
    target=723902/5046.15
    saving=elapsed-intervals/target
    print("GAP",intervals,"s",elapsed,"between_sends_s",elapsed-sum(secs.values()),"actual",intervals/elapsed,
          "published",target,"pct_throughput_needed",100*(target*elapsed/intervals-1),
          "pct_time_to_remove",100*saving/elapsed,"seconds_to_remove",saving)
    print("IF_ONLY group intervals seconds percent_of_wall current_intervals_s required_intervals_s required_speedup")
    for group in [*sorted(secs,key=secs.get,reverse=True),"long_math","all_math","non_math"]:
        keys=([group] if group in secs else (["aime15","aime30"] if group=="long_math"
              else [k for k in secs if k.startswith("aime")== (group=="all_math")]))
        n=sum(counts[k] for k in keys)
        t=sum(secs[k] for k in keys)
        print("IF_ONLY",group,n,round(t,6),round(100*t/elapsed,4),round(n/t,4),
              round(n/(t-saving),4) if t>saving else "impossible", round(t/(t-saving),5) if t>saving else "impossible")
    print("Unchanged output lengths, unchanged time outside selected group, no overlap.")

def structured():
    source=here.parents[2]/"14"/"GB10-030--predict-repeated-structures-in-native-qwen4-without-changing-target-decoding"/"scripts/06-summary.txt"
    rows=[line.split() for line in source.read_text().splitlines() if line.startswith("RUN ")]
    assert [r[1] for r in rows]==["a1","b1","b2","a2"]
    return median(float(r[5]) for r in rows[1:3])

if __name__=="__main__":
    counts,times,elapsed,quality=parse(here/"10-corpus.txt")
    print("MATH",dict(quality))
    print("JSONL local",structured(),"published",8191/32.72)
    budgets(counts,times,elapsed)
