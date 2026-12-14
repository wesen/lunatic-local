"""Check every predicted ID against the corresponding old or corrected distributions."""
from pathlib import Path
import statistics as st
import runpy,hashlib,json,gzip,sys
s=Path(__file__).resolve().parent
r=next(s.parents[1].glob("GB10-049--*"))/"scripts"
ids=json.loads((r/"00-ids.json").read_text())
_,pred=runpy.run_path(str(r/"04-reduce.py"))["load_native"]()
def parse(data):
    order=[]
    times=[]
    for line in data.splitlines():
        if line.startswith('TRIAL '):
            _,a=line.split()
            order.append(a)
            times.append({})
            arm=None
        if line.startswith("ARM "):
            assert int(line.split()[1])==15 and arm is None
            for key in ["fp8_dense_in","mxfp8_wo","fp8_unembed","kv_fp8"]:assert key+": true" in line
            arm=order[-1]+"15"
        if line.startswith("CLOCK "):
            _,mask,name,pf_ns,step_ns,out=line.split(" ",5)
            assert arm and mask=="15" and name not in times[-1]
            target=pred[arm]
            expected=[target[name,j,ids[name][j]] for j in range(256,512)]
            got=json.loads(out)
            assert got==expected,(arm,name,next((i for i,(a,b) in enumerate(zip(got,expected)) if a!=b),None))
            times[-1][name]=int(pf_ns),int(step_ns)
    assert order==["original","clipped","clipped","original","clipped","original","original","clipped"]
    assert all(list(v)==list(ids) for v in times)
    print("MATCHES",len(times)*len(ids)*256,"of",len(times)*len(ids)*256)
    for group in [*ids,"all"]:
        for i,(tag,n) in enumerate([("prefill",255),("step",256)]):
            rates=[]
            for trial in times:
                t=[v[i] for name,v in trial.items() if group=="all" or name==group]
                rates.append(n*len(t)*1e9/sum(t))
            a=[v for key,v in zip(order,rates) if key=="original"]
            b=[v for key,v in zip(order,rates) if key=="clipped"]
            p,q=map(st.harmonic_mean,(a,b))
            pairs=[100*(y/x-1) for x,y in zip(a,b)]
            print(tag,group,"before",p,"after",q,"pct",100*(q/p-1),"pair_mean",st.mean(pairs),"pair_sd",st.stdev(pairs),
                  "pairs",*pairs,"runs",*rates)
if __name__=="__main__":
    data=gzip.decompress((s/sys.argv[1]).read_bytes())
    print("INPUT",hashlib.sha256(data).hexdigest())
    parse(data.decode())
