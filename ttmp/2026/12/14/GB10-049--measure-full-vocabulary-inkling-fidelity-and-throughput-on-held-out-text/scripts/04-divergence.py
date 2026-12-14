#!/usr/bin/env python3
"""Forward KL on exactly aligned histories. All reductions and probability calculations use FP64."""
from pathlib import Path
import sys,json,math,hashlib,datetime
import numpy as np
here=Path(__file__).resolve().parent
width=200058
rows=768
def now():
    return datetime.datetime.now(datetime.timezone.utc).isoformat()
def dist(z):
    logp=np.array(z,dtype=np.float64,copy=True)
    logp-=logp.max(axis=-1,keepdims=True)
    p=np.exp(logp)
    s=p.sum(axis=-1,keepdims=True)
    logp-=np.log(s)
    p/=s
    return logp,p
def support(v):
    # Use every reported logp, except if rounding made the represented mass >= 1.
    # Then merge the largest item into the residual group for *all* candidates.
    order=sorted(v,key=lambda k:(-v[k],k))
    mass=math.fsum(math.exp(v[k]) for k in order)
    if mass>=1:order=order[1:]
    tail=1-math.fsum(math.exp(v[k]) for k in order)
    assert tail>0 and order
    return np.array(order),np.array([v[k] for k in order]+[math.log(tail)]),mass
def collapse(p,idx):
    values=p[idx].tolist()
    # Sum the omitted probabilities directly. 1 - selected_mass loses precision at small tail mass.
    original=p[idx]
    p[idx]=0.
    tail=float(p.sum())
    p[idx]=original
    assert tail>0 and min(values)>0
    return np.array(values+[tail],dtype=np.float64)
def divergence(p,logp,logq):
    return (p*(logp-logq)).sum(axis=-1)
def check():
    a,b=dist(np.log(np.array([[.25,.125,.5,.125],[.125,.25,.375,.25]])))
    exact=sum(x*math.log(x/y) for x,y in zip((.25,.125,.5,.125),(.125,.25,.375,.25)))
    assert abs(divergence(b[0],a[0],a[1])-exact)<=4*np.finfo(float).eps
    assert divergence(b,a,a).tolist()==[0.,0.]
    idx,ll,raw=support({0:math.log(.125),1:math.log(.25)})
    assert set(idx)=={0,1} and raw<1
    old=b.copy()
    sub=collapse(b[0],idx)
    assert np.array_equal(b,old)
    assert 0<divergence(sub,np.log(sub),ll)<exact
    j,w,m=support({0:0.,1:-60.})
    assert j.tolist()==[1] and m==1 and np.isfinite(w).all()
    print("PASS identity, explicit four-event calculation, grouping, mass rounding and unchanged buffers")
def external(path,meta):
    out={}
    for line in path.read_text().splitlines():
        if not line.startswith("VF "):continue
        _,k,i,y,payload=line.split(" ",4)
        ix=(k,int(i),int(y))
        assert ix not in out
        v={int(j):float(lp) for j,lp in json.loads(payload).items()}
        assert 20<=len(v)<=21 and int(y) in v and all(0<=j<width and math.isfinite(x) for j,x in v.items())
        out[ix]=v
    assert list(out)==meta
    return [out[k] for k in meta]
def execute(root,log):
    payload=(here/"00-ids.json").read_bytes()
    assert hashlib.sha256(payload).hexdigest()=="7fdf278edca5fbd30ce6e5e230d6c1fa3c53418492b24a42541fd658c8d127d9"
    meta=[(k,j,x[j]) for k,x in json.loads(payload).items() for j in range(256,512)]
    assert len(meta)==rows
    vf=external(log,meta)
    supports=[support(v) for v in vf]
    print("VLLM",len(vf),"mass_ge_1",sum(m>=1 for _,_,m in supports),"max_mass",max(m for _,_,m in supports))
    allfiles={f"ref-{ref}":root/f"ref-{ref}.bin" for ref in ("bf","fp32")}
    for arm in ("original","clipped"):
        for mask in ([0,15] if arm=="original" else range(16)):
            allfiles[arm+str(mask)]=root/arm/f"m{mask}.bin"
    mats={}
    for k,path in allfiles.items():
        assert path.stat().st_size==rows*width*4
        with path.open("rb") as f:print("HASH",k,hashlib.file_digest(f,"sha256").hexdigest())
        mats[k]=np.memmap(path,dtype="<f4",mode="r",shape=(rows,width))
    # One group of four FP64 rows is 6.1 MiB, keeping the live FP64 arrays below 128 MiB.
    print("COLUMNS", "ref corpus j label reference_id candidate candidate_id reference_nll candidate_nll full_KL grouped_KL selected_count")
    for start in range(0,rows,4):
        sl=slice(start,start+4)
        info=meta[sl]
        targets=[y for _,_,y in info]
        base={k:dist(mats[k][sl]) for k in ("ref-bf","ref-fp32")}
        sup=supports[sl]
        grouped={k:[collapse(p,idx) for p,(idx,_,_) in zip(pp,sup,strict=True)] for k,(_,pp) in base.items()}
        for name,m in list(mats.items())+[("vllm",None)]:
            if name=="vllm":
                ids=np.array([max(v,key=v.get) for v in vf[sl]])
                nll=[-v[t] for v,t in zip(vf[sl],targets,strict=True)]
                tails=[w for _,w,_ in sup]
            else:
                logq,q=base[name] if name in base else dist(m[sl])
                assert np.isfinite(logq).all()
                ids=q.argmax(axis=1)
                nll=-logq[range(len(info)),targets]
                tails=[np.log(collapse(row,idx)) for row,(idx,_,_) in zip(q,sup,strict=True)]
            for ref,(logp,p) in base.items():
                full=divergence(p,logp,logq) if name!="vllm" else None
                for i,(tag,j,y) in enumerate(info):
                    a=grouped[ref][i]
                    projected=divergence(a,np.log(a),tails[i])
                    print("ROW",ref,tag,j,y,p[i].argmax(),name,ids[i],-logp[i,y],nll[i],full[i] if full is not None else "-",projected,len(a)-1)
        if start%256==0:print("PROGRESS",start,now(),flush=True)
    print("COMPLETE",now())
if __name__=="__main__":
    check()
    if len(sys.argv)>1:execute(*map(Path,sys.argv[1:]))
