#!/usr/bin/env python3
"""Check every completed pool's 128 FP8 bytes and two scale bytes, before and after decode."""
from pathlib import Path
import hashlib,gzip,json
here=Path(__file__).resolve().parent
rows={}
history={}
lengths=set()
digests={}
for tag in ("pre","post"):
    for line in (here/("02-"+tag+".txt")).read_text().splitlines():
        if line.startswith("MODE "):mode=line.split()[1]
        elif line.startswith("INPUT "):
            _,n,j=line.split(" ",2)
            prompt=json.loads(j)
            assert len(prompt)==int(n)
            assert history.setdefault(int(n),prompt)==prompt
        elif line.startswith(("PRE ","POST ")):
            stage,s,n,extra=line.split(" ",3)
            assert mode==tag+"-"+s
            n=int(n)
            lengths.add(n)
            size,j=(extra.split(" ",1) if stage=="POST" else extra.split(" ",1)[1].split(" ",1))
            step="" if stage=="PRE" else "-post"
            out=json.loads(j)
            count=(n+len(out)-1 if step else n)//4
            name=f"{mode}-{n}{step}.bin"
            rows[tag,int(s),n,step]=(out,count,size,name)
        elif ".bin" in line:
            sha,path=line.split()
            if path.endswith(".bin"):digests[Path(path).name]=sha
assert len(lengths)==3 and {2051,4099}<=lengths
def read(tag,num,n,step):
    out,count,size,name=rows[tag,num,n,step]
    with gzip.open(here/"observed"/(name+".gz")) as f:b=f.read()
    assert len(b)==10*count*130==int(size)
    assert digests[name]==hashlib.sha256(b).hexdigest()
    return out,[b[130*count*i:130*count*(i+1)] for i in range(10)]
assert len(rows)==24
if __name__=='__main__':
    for n in sorted(lengths):
        for post in ("","-post"):
            baseline,data=read("pre",1,n,post)
            for tag,num in (("pre",2),("post",1),("post",2)):
                out,b=read(tag,num,n,post)
                diffs=[sum(x!=y for x,y in zip(u,v)) for u,v in zip(data,b)]
                same=baseline==out if post else baseline[0]==out[0]
                print("COMPARE",n,post or "-pre",tag,num,"head_ids_equal",same,
                      "bytes_per_layer",len(b[0]),"unequal",diffs)
                if tag=="post":assert same and not any(diffs)
