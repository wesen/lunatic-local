#!/usr/bin/env python3
"""Use raw timings from 03-latency.sh, including both first requests and repeats."""
from pathlib import Path
import json
from statistics import mean,median

def read(path,expected):
    replies={}
    for line in path.read_text().splitlines():
        if line.startswith("SUITE "):mode=line.split()[-1]
        if "REPLY {" not in line:continue
        row,_=json.JSONDecoder().raw_decode(line[line.index("REPLY {")+6:])
        key=mode,row["name"],row["rep"]
        assert key not in replies
        replies[key]=row
        u=row["usage"]
        if mode=="long":
            assert row["text"].strip()=={"canary":"408","long":"485217","follow":"712584"}[key[1]]
            assert row["finish"]=="stop" and row["reasoning_chars"]==0
        assert u["prompt_tokens_details"]["cached_tokens"]==(expected if key[1]=="follow" else 0)
    assert len(replies)==14
    strict=[(k,r["history_sha256"],r["digest"],r["finish"],r["usage"]["prompt_tokens"],r["usage"]["completion_tokens"])
            for k,r in replies.items()]
    first=replies["long","long",0]
    follow=replies["long","follow",0]
    rates=[r["tps"] for (s,n,_),r in replies.items() if s=="single" and n in ("code","struct","prose")]
    assert len(rates)==9
    return strict,[first["wall_ms"],follow["wall_ms"],follow["first_ms"],first["wall_ms"]+follow["wall_ms"],median(rates)]

groups={"off":[],"on":[]}
anchor=None
for tag in ("off1","on1","on2","off2"):
    rows,data=read(Path("03-"+tag+".txt"),6144 if tag.startswith("on") else 0)
    if anchor is None:anchor=rows
    assert rows==anchor
    print(tag,*data)
    groups[tag[:-1]].append(data)
print("14 identical records across all arms, strict digits and stop verified")
for key,a,b in zip(("first_total_ms","follow_total_ms","follow_first_ms","both_total_ms","single_median"),zip(*groups["off"]),zip(*groups["on"])):
    print(key,"off",mean(a),"on",mean(b),"off/on",mean(a)/mean(b),"change_percent",100*(mean(b)/mean(a)-1))
