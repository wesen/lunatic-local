#!/usr/bin/env python3
import json
from pathlib import Path

def rows(name):
    r=[json.loads(s[6:]) for s in (Path(__file__).parent/name).read_text().splitlines() if s.startswith('REPLY ')]
    assert len(r)==5
    return r

for a,b,c in zip(rows("01-before.txt"), rows("04-plain.txt"), rows("04-df2.txt")):
    for key in ("name","rep","request_sha256","history_sha256","limit"):
        assert a[key]==b[key]==c[key],key
    for key in ("finish","digest","usage","text","reasoning_chars"):
        assert b[key]==c[key],(key,b[key],c[key])
    assert (a["digest"]==c["digest"])==(a["rep"] in [0,3])
    print(a["rep"],a["name"],"ordinary = df2",c["digest"],b["tps"],c["tps"],b["wall_tps"],c["wall_tps"])
