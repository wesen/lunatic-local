"""Join sampled and teacher rows from the ephemeral worker to the two checkpoint calculations."""
import hashlib, json, runpy, sys
from pathlib import Path
import numpy as np

here=Path(__file__).resolve().parent
base=runpy.run_path(str(here/"04-divergence.py"))
width=base["width"]
dist=base["dist"]
divergence=base["divergence"]
def triples(path):
    with path.open("rb") as f:
        while f.tell()<path.stat().st_size:
            a,b,z=(np.load(f,allow_pickle=False) for _ in range(3))
            assert z.dtype==np.float32 and z.ndim==2 and z.shape[1]==width
            yield a.reshape(-1),b.reshape(-1),z

def sha(file):
    with file.open("rb") as f:return hashlib.file_digest(f,"sha256").hexdigest()

def score(root,work,log,original):
    source=here/"00-ids.json"
    assert sha(source)=="7fdf278edca5fbd30ce6e5e230d6c1fa3c53418492b24a42541fd658c8d127d9"
    rows=json.loads(source.read_bytes())
    meta=[(tag,j,seq[j]) for tag,seq in rows.items() for j in range(256,512)]
    http=base["external"](log,meta)
    historical=base["external"](original,meta)
    live={}
    for line in log.read_text().splitlines():
        if not line.startswith("LAST "):continue
        _,tag,j,y,t,s=line.split(" ",5)
        key=(tag,int(j),int(y))
        assert key not in live
        live[key]=(int(t),{int(i):x for i,x in json.loads(s).items()})
    assert list(live)==meta
    refs={}
    for k in ("ref-bf","ref-fp32"):
        path=root/(k+".bin")
        print("HASH",k,sha(path))
        refs[k]=np.memmap(path,dtype="<f4",mode="r",shape=(len(meta),width))
    for which in ("prefill","last"):
        path=work/(which+".bin")
        print("HASH",which,sha(path))
        cap=triples(path)
        errs=[]
        ties=0
        for i,key in enumerate(meta):
            tag,j,y=key
            seq=rows[tag]
            if which=="prefill":
                if j==256:
                    tokens,pos,z=next(cap)
                    print("BATCH",which,tag,tokens.shape,pos,z.shape,flush=True)
                    assert pos.tolist()==[0,len(z)] and 511<=len(z)<=512
                    assert tokens[:511].tolist()==seq[1:512]
                row=z[j-1]
                reported=http[i]
                winner=max(reported,key=reported.get)
            else:
                tokens,pos,z=next(cap)
                if j==256:print("BATCH",which,tag,tokens.shape,pos,z.shape,flush=True)
                assert tokens.tolist()==[seq[j-1]] and pos.tolist()==[j-1] and len(z)==1
                row=z[0]
                winner,reported=live[key]
            assert np.isfinite(row).all()
            assert row[winner]==row.max(),(key,winner,row.argmax())
            ties+=int(winner!=row.argmax())
            logq,_=dist(row)
            errs.append(max(abs(logq[t]-lp) for t,lp in reported.items()))
            for name,mat in refs.items():
                logp,p=dist(mat[i])
                print("ROW",name,tag,j,y,p.argmax(),which,row.argmax(),-logp[y],-logq[y],divergence(p,logp,logq),winner)
        assert next(cap,None) is None
        print("API",which,"max_abs_logp_diff",max(errs),"tie_id_difference",ties,
              "prefill_unchanged",sum(a==b for a,b in zip(http,historical)))
    print("COMPLETE",base["now"]())

if __name__=="__main__":
    base["check"]()
    if len(sys.argv)>1:score(*map(Path,sys.argv[1:]))
