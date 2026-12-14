"""Validate pairings, report common-support and full scores, and select one conversion to remove."""
from pathlib import Path
from collections import defaultdict,Counter
import gzip,math,json,sys,hashlib
from statistics import fmean
here=Path(__file__).resolve().parent
def lines(which):
    data=gzip.decompress((here/which).read_bytes())
    print("INPUT",which,hashlib.sha256(data).hexdigest())
    return data.decode().splitlines()
def load_native():
    hashes={}
    preds=defaultdict(dict)
    for line in lines("02-native.txt.gz"):
        s=line.split()
        if line.startswith("RUN "):arm=s[1]
        if line.startswith("ARM "):
            label=arm+s[1]
            assert s[2]=="taps=false" and label not in preds
            for bit,flag in enumerate(["fp8_dense_in","mxfp8_wo","fp8_unembed","kv_fp8"]):
                state=str(bool(int(s[1]) & (1<<bit))).lower()
                assert flag+": "+state in line
        if line.startswith("TARGET "):
            key=(s[1],int(s[2]),int(s[3]))
            assert key not in preds[label]
            preds[label][key]=int(s[4])
        if line.endswith(".bin"):
            assert s[1]=="m"+label.removeprefix(arm)+".bin" and label not in hashes
            hashes[label]=s[0]
    assert len(hashes)==len(preds)==18
    return hashes,preds
def main():
    ids=json.loads((here/"00-ids.json").read_bytes())
    keys=[(source,j,seq[j]) for source,seq in ids.items() for j in range(256,512)]
    assert len(keys)==768
    hashes,preds=load_native()
    assert all(list(p)==keys for p in preds.values())
    for line in lines("01-reference.txt.gz"):
        if line.startswith("HASH "):
            _,p,h=line.split()
            hashes[Path(p).stem]=h
    assert len(hashes)==20
    vf={}
    for line in lines("03-serve.txt.gz"):
        if line.startswith("VF "):
            _,tag,j,y,data=line.split(" ",4)
            key=tag,int(j),int(y)
            assert key not in vf
            vf[key]={int(k):v for k,v in json.loads(data).items()}
    assert list(vf)==keys
    dropped={k for k,v in vf.items() if math.fsum(math.exp(x) for x in v.values())>=1}
    print("GROUPS","raw_count",dict(Counter(map(len,vf.values()))),"merged",len(dropped))
    refs=["ref-bf","ref-fp32"]
    cand=refs+["original0","original15"]+["clipped"+str(i) for i in range(16)]+["vllm"]
    observed={}
    log=defaultdict(dict)
    for line in lines("04-full.txt.gz"):
        if line.startswith("VLLM "):print(line)
        if line.startswith("HASH "):
            _,name,h=line.split()
            assert name not in observed
            observed[name]=h
        if not line.startswith("ROW "):continue
        _,ref,source,j,y,a,c,b,n1,n2,full,grouped,count=line.split()
        key=(source,int(j),int(y))
        v=vf[key]
        assert int(count)==len(v)-int(key in dropped)
        if c in preds:assert int(b)==preds[c][key],(c,key,b,preds[c][key])
        if c=="vllm":
            assert v[int(b)]==max(v.values()) and -v[int(y)]==float(n2)
        full=None if full=="-" else float(full)
        grouped=float(grouped)
        assert (full is None)==(c=="vllm")
        if ref==c:assert full==grouped==0 and n1==n2 and a==b
        assert all(map(math.isfinite,[float(n1),float(n2),grouped])) and (full is None or math.isfinite(full))
        assert key not in log[ref,c]
        log[ref,c][key]=int(a),int(b),float(n1),float(n2),full,grouped
    assert observed==hashes and len(log)==len(refs)*len(cand)
    assert all(list(v)==keys for v in log.values())
    print("VERIFIED",len(observed),"hashes",len(log)*len(keys),"paired scores")
    print("BOUNDS",min(r[5] for v in log.values() for r in v.values()),
          min(r[4]-r[5] for v in log.values() for r in v.values() if r[4]!=None))
    scores={}
    print("FIELDS ref source candidate n match top1_percent label_nll ppl full_kl grouped_kl smaller_grouped_than_vllm larger_grouped_than_vllm")
    for ref in refs:
        for source in ["all",*ids]:
            for c in cand:
                kk=[k for k in keys if source=="all" or source==k[0]]
                rr=[log[ref,c][k] for k in kk]
                assert all((r[0],r[2])==(log[ref,ref][k][0],log[ref,ref][k][2]) for k,r in zip(kk,rr))
                assert all((r[1],r[3])==(log[refs[0],c][k][1],log[refs[0],c][k][3]) for k,r in zip(kk,rr))
                eq=sum(a==b for a,b,*_ in rr)
                nll=fmean(r[3] for r in rr)
                full=fmean(r[4] for r in rr) if c!="vllm" else None
                group=fmean(r[5] for r in rr)
                gains=[log[ref,"vllm"][k][5]-r[5] for k,r in zip(kk,rr)]
                scores[ref,source,c]=full
                print("SCORE",ref,source,c,len(rr),eq,100*eq/len(rr),nll,math.exp(nll),full,group,
                      sum(g>0 for g in gains),sum(g<0 for g in gains))
            for bit in [1,2,4,8]:
                means=[scores[ref,source,"clipped"+str(i+bit)]-scores[ref,source,"clipped"+str(i)]
                       for i in range(16) if not i&bit]
                print("EFFECT",ref,source,"adding",bit,min(means),fmean(means),max(means))
            best=min((14,13,11,7),key=lambda i:scores[ref,source,"clipped"+str(i)])
            print("SINGLE",ref,source,best)
    print("SELECT",min((14,13,11,7),key=lambda i:scores["ref-bf","all","clipped"+str(i)]))
if __name__=="__main__":main()
