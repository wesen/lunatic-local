"""Compare the old and new schedule on the same ranks and histories and validate every reported byte count."""
from pathlib import Path
import ast,gzip,hashlib,sys
def parse(path):
    b=path.read_bytes()
    if path.suffix==".gz":
        b=gzip.decompress(b)
    print("INPUT",hashlib.sha256(b).hexdigest())
    cases={}
    for part in b.decode().split("\nTEST ")[1:]:
        title,rest=part.split("\n",1)
        mode,version,slots,cap=title.split()
        slots,cap=int(slots),int(cap)
        assert rest.splitlines().count("ENDTEST")==1
        key=mode,version,slots,cap
        assert key not in cases
        steps,ids=[],{}
        hc,alloc=None,None
        for line in rest.splitlines():
            if line.startswith('HC '):
                assert hc is None
                hc=list(map(int,line.split()[1:]))
            if line.startswith('ALLOC '):
                assert alloc is None
                alloc=list(map(int,line.split()[1:]))
            if line.startswith('CHECK '):
                _,active,width,pos,row=line.split(' ',4)
                steps.append((int(active),int(width),int(pos),ast.literal_eval(row)))
            if line.startswith('IDS '):
                _,active,row=line.split(' ',2)
                assert int(active) not in ids
                ids[int(active)]=ast.literal_eval(row)
        assert hc[:2]==alloc[:2]==[slots,cap]
        rows=max(64,slots*16)
        target=max(rows,cap)
        assert alloc[2:6]==[target,target,rows,min(rows,256)],alloc
        expected=max(target,16*8,4*min(target,512) if version!="old" else 0)
        assert hc[2:]==[expected*260*4,260],(key,hc,expected)
        batches=[slots] if slots<64 else [5,9,16,32,64]
        assert list(ids)==batches
        declared=[int(x.split()[1]) for x in rest.splitlines() if x.startswith("LENGTH ")]
        plen=int(mode[3:]) if mode.startswith("len") else 46
        if declared or mode.startswith("len"):
            assert declared==[plen]
        assert plen<=cap
        assert [(n,w) for n,w,_,_ in steps]==[(n,w) for n in batches for w in [8,16,8]]
        for n,answer in ids.items():
            assert answer[1:]==sum((v for a,_,_,v in steps if a==n),[])
            consumed=plen
            for a,_,pos,tokens in steps:
                if a==n:
                    consumed+=len(tokens)
                    assert consumed==pos
        assert all(w*n<=min(alloc[2:5]) and 0<len(t)<=w for n,w,pos,t in steps)
        cases[key]=(steps,ids,hc[2],alloc[6])
    return cases
def check(cases):
    negative=0
    total=0
    for mode in ["forced","natural"]:
        for n in [2,8,64]:
            old,small=((cases[mode,"old",n,cap]) for cap in [2048,64])
            print("CONTROL",mode,n,"small_matches_default",small[:2]==old[:2])
            negative+=int(small[:2]!=old[:2])
            for cap in ([2048,64,4096] if n<64 else [2048,64]):
                fixed=cases[mode,"fixed",n,cap]
                assert old[:2]==fixed[:2],(mode,n,cap,old[1],fixed[1])
                assert old[3]==small[3]==fixed[3]
                extra=fixed[2]-small[2] if cap==64 else 0
                count=sum(k*len(v) for k,v in fixed[1].items())
                print("MATCH",mode,n,cap,"verified_rows",sum(k*w for k,w,p,t in fixed[0]),"returned_ids",count,
                      "hc_bytes",fixed[2],"extra_at_min",extra)
                total+=count
    assert len(cases)==28
    print("TOTAL returned ids checked against old default",total,"negative_controls",negative)
if __name__=="__main__":
    check(parse(Path(sys.argv[1])))
