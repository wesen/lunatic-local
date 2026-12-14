"""Check deterministic fields, stream length and response channels for fresh Spark servers."""
from collections import defaultdict
from pathlib import Path
import gzip,sys,json,hashlib,statistics

def read(p):
    b=Path(p).read_bytes()
    if p.endswith(".gz"): b=gzip.decompress(b)
    print("INPUT",Path(p).name,hashlib.sha256(b).hexdigest())
    return b.decode()

def parse(s,marker):
    out=defaultdict(list)
    for section in s.split("\n"+marker+" ")[1:]:
        head,body=section.split("\n",1)
        name,num,arm=head.split()
        if name not in ("dense","flint","moe"):continue
        assert "\nEND"+marker+" "+head in body
        rows=[]
        for line in body.splitlines():
            if "REPLY {" in line:
                x,_=json.JSONDecoder().raw_decode(line.split("REPLY ",1)[1])
                if not x["reasoning_chars"]:
                    assert x["digest"]==hashlib.sha256(("\0"+x["text"]).encode()).hexdigest()
                rows.append(x)
        assert len(rows)==11
        assert all(x["usage"]["completion_tokens"]==128 for x in rows[2:])
        assert int(num)==1+len(out[name])
        print("SERVER",name,num,arm,"arithmetic",repr(rows[0]["text"]),"reasoning",rows[0]["reasoning_chars"],
              "prompt",rows[0]["usage"]["prompt_tokens"],"completion",rows[0]["usage"]["completion_tokens"])
        for family in ("code","struct","prose"):
            v=[x for x in rows if x["name"]==family]
            assert len(v)==3 and len({x["request_sha256"] for x in v})==1
            print("REPEAT",name,num,arm,family,"unique",len({key(x) for x in v}),
                  "channels",[(x["reasoning_chars"],len(x["text"]),x["text"].count("</think>")) for x in v],
                  "digests",*[x["digest"][:12] for x in v])
        out[name].append((arm,rows))
    return out

def key(x):
    return (x["digest"],x["usage"]["completion_tokens"],x["finish"],x["reasoning_chars"])

def check(name,tag,a,b):
    diffs=[]
    assert len(a)==len(b)==11
    for x,y in zip(a,b):
        assert (x["name"],x["rep"],x["request_sha256"])==(y["name"],y["rep"],y["request_sha256"])
        if key(x)!=key(y):
            i=next((k for k,(s,t) in enumerate(zip(x["text"],y["text"])) if s!=t),None)
            diffs.append((x["name"],x["rep"],i,x["reasoning_chars"],y["reasoning_chars"]))
    print("CHECK",name,tag,"same",len(a)-len(diffs),"of",len(a),"differences(name,rep,visible_index,reason_a,reason_b)",diffs)

def report(name,group,labels):
    assert [r for r,_ in group]==labels
    v=[r for _,r in group]
    check(name,labels[0]+"-repeat",v[0],v[3])
    check(name,labels[1]+"-repeat",v[1],v[2])
    for i,j in [(0,1),(3,2)]:check(name,"pair"+str(i+1)+"-"+str(j+1),v[i],v[j])
    t=[statistics.median(x["tps"] for x in r[2:]) for r in v]
    print("RATE",name,labels[0],(t[0]+t[3])/2,labels[1],(t[1]+t[2])/2,
          "delta_pct",100*((t[1]+t[2])/(t[0]+t[3])-1),"runs",*t)

if __name__=="__main__":
    original=parse(read(sys.argv[1]),"BENCH")
    assert sorted(original)==["dense","flint","moe"]
    for name,group in original.items():report(name,group,["old50","merge50","merge50","old50"])
    for p in sys.argv[2:]:
        experiment=parse(read(p),"TRIAL")
        for name,group in experiment.items():
            report(name,group,["0","1","1","0"])
            for i,(arm,rows) in enumerate(group):check(name,"old50-vs-"+arm+"-"+str(i+1),original[name][0][1],rows)
