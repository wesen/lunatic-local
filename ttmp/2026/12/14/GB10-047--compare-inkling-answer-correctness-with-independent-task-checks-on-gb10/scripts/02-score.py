#!/usr/bin/env python3
"""Locked exact outputs. A secondary content check allows one Markdown fence."""
from pathlib import Path
from collections import defaultdict
from itertools import combinations
import json,gzip,sys,re,math,hashlib,statistics

root=Path(__file__).resolve().parent
q=(root/"00-cases.json").read_bytes()
assert hashlib.sha256(q).hexdigest()=="bf092592e63e9cea3d6a577775744c1ae0c04d768b7c295426c63e13dcfa5a69"
cases={c["key"]:c for c in json.loads(q)}
def parse_json(s):
    def unique(entries):
        out=dict(entries)
        if len(out)!=len(entries):raise ValueError("duplicate key")
        return out
    try:return json.loads(s,object_pairs_hook=unique)
    except ValueError:return None

def grade(c,s):
    text=s.strip()
    family=c["family"]
    expected=c["expected"]
    def typed(t):
        if family=="json":
            v=parse_json(t)
            ok=(type(v)==dict and set(v)=={"id","count"} and type(v["id"])==str and type(v["count"])==int)
            return ok,ok and v==expected
        pattern={"copy":r"[a-zA-Z0-9]{5}(?:-[a-zA-Z0-9]{5}){2,4}","retrieval":r"[0-9]{6}",
                 "arithmetic":r"(?:0|-?[1-9][0-9]*)"}[family]
        return bool(re.fullmatch(pattern,t)),t==str(expected)
    ok,exact=typed(text)
    wrapped=re.fullmatch(r"\x60{3}(?:json|txt|text)?\s*\n(.*?)\n\x60{3}",text,flags=re.S)
    relaxed=exact or (wrapped is not None and typed(wrapped[1].strip())[1])
    return ok,exact,relaxed

def read(path):
    d={}
    data=path.read_bytes()
    if path.suffix==".gz":data=gzip.decompress(data)
    print("INPUT",path.name,hashlib.sha256(data).hexdigest())
    for s in data.decode().splitlines():
        if not s.startswith("RECORD "):continue
        r=json.loads(s[7:])
        k=r["key"]
        c=cases[k]
        p,y=r["prompt"],r["ids"]
        assert k not in d and len(p)==r["np"] and len(y)==r["n"] and 0<len(y)<=c["limit"]
        assert p[-1]==200010 and y[0]==200001 and (c["family"]!="retrieval" or len(p)>1024)
        assert r["finish"] in ("stop","length")
        if r["finish"]=="length":assert len(y)==c["limit"]
        ok,exact,relaxed=grade(c,r["answer"])
        r["format"]=int(ok)
        r["exact"]=int(exact)
        r["fence"]=int(relaxed)
        r["length"]=int(r["finish"]=="length")
        r["empty"]=int(not r["answer"].strip())
        r["pass"]=r["exact"]*(1-r["length"])
        d[k]=r
    assert set(d)==set(cases)
    return d

def sign(w,l):
    n=w+l
    return min(1,2*sum(math.comb(n,j) for j in range(min(w,l)+1))/2**n)

def fixture_test():
    assert sign(0,0)==1 and sign(0,4)==.125
    for c in cases.values():
        v=c["expected"]
        text=json.dumps(v) if type(v)==dict else str(v)
        assert grade(c,text)==(True,True,True)
        assert grade(c,"\x60\x60\x60\n"+text+"\n\x60\x60\x60")== (False,False,True)
        for t in ("", "Expected "+text, text+" extra", text+" "+text):
            assert not grade(c,t)[1]
        if type(v)==dict:
            assert grade(c,json.dumps(dict(reversed(list(v.items())))))[1]
            assert not grade(c,'{"id":"x",'+text[1:])[1]
            assert not grade(c,json.dumps(dict(v,count=float(v["count"]))))[0]
        if c["family"]=="arithmetic":
            assert not grade(c,text+"0")[1]
            assert not grade(c,"0"+text)[0]
    print("PASS 40 positive, 40 fenced, 160 negative, arithmetic and JSON type/duplicate tests")
    print("PASS exact conditional two-sided sign test edge cases")

if __name__=="__main__":
    fixture_test()
    if len(sys.argv)==1:sys.exit(0)
    data={Path(p).name.split(".")[0]:read(Path(p)) for p in sys.argv[1:]}
    prompts=next(iter(data.values()))
    assert all(q[k]["prompt"]==prompts[k]["prompt"] for q in data.values() for k in cases)
    print("PROMPTS",len(prompts),sum(z["np"] for z in prompts.values()),min(z["np"] for z in prompts.values()),max(z["np"] for z in prompts.values()))
    for k,c in cases.items():
        print("ANSWERS",k,json.dumps([x[k]["answer"] for x in data.values()]))
    for fam in [None,"arithmetic","json","copy","retrieval"]:
        keys=[k for k,c in cases.items() if fam is None or c["family"]==fam]
        for label,x in data.items():
            print("SCORE",fam or "all",label,len(keys),*(str(z)+"="+str(sum(x[k][z] for k in keys)) for z in
                ("pass","exact","format","fence","length","empty","n")))
        for a,b in combinations(data,2):
            x,y=data[a],data[b]
            wins=[k for k in keys if x[k]["pass"]>y[k]["pass"]]
            loss=[k for k in keys if x[k]["pass"]<y[k]["pass"]]
            eq=sum(x[k]["ids"]==y[k]["ids"] for k in keys)
            ans=sum(x[k]["answer"].strip()==y[k]["answer"].strip() for k in keys)
            print("PAIR",fam or "all",a,b,"tokens_equal",eq,"answers_equal",ans,"wins",wins,"loss",loss,
                  "exact_sign",sign(len(wins),len(loss)))
