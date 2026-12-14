#!/usr/bin/env python3
"""Check each fixed-history target row and compare four binary precision choices."""
from collections import Counter,defaultdict
from pathlib import Path
import json,sys,gzip,statistics,hashlib,math
here=Path(__file__).resolve().parent
fixed=json.loads((here/"00-fixed.json").read_text())

def read(path):
    payload=path.read_bytes()
    if path.suffix==".gz":
        payload=gzip.decompress(payload)
    print("UNCOMPRESSED",hashlib.sha256(payload).hexdigest())
    data={}
    mode=None
    for line in payload.decode().splitlines():
        f=line.split()
        if not f:continue
        if line in ("PROBE","CONTROL","MATRIX"):
            mode=line
        elif f[0]=="ARM":
            k=(mode,int(f[1]))
            assert f[2]==("taps=true" if mode=="CONTROL" else "taps=false")
            assert k not in data
            d=data[k]={}
        elif f[0]=="FIRST":
            _,h,name,np,t,y=f
            assert int(np)==len(fixed[name]["prompt"]) and int(y)==fixed[name][h][0]
            assert t==y
            assert (h,name,0) not in d
            d[h,name,0]=(int(t),int(y))
        elif f[0]=="SCORE":
            _,h,name,i,pred,snd,y,r,top,second,lp,a,ap=f
            j=int(i)
            assert int(y)==fixed[name][h][j]
            assert int(a)==fixed[name]["prior" if h=="external" else "native"][j]
            assert (h,name,j) not in d and (h,name,j-1) in d
            assert int(r)>=1 and int(snd)!=int(pred)
            assert float(top)>=float(second) and float(top)>=max(float(lp),float(ap))
            assert (pred==y)==(int(r)==1)
            assert float(top)<=0 and math.isfinite(float(lp))
            d[h,name,j]=(int(pred),int(y),int(r),float(top)-float(lp),float(lp),int(a),float(ap),int(snd),float(top),float(second))
    return data

def main(path):
    data=read(path)
    p=data.pop(("PROBE",15))
    assert len(p)==2
    assert len(data)==17
    assert data["CONTROL",15]==data["MATRIX",15]
    print("CONTROL both histories exact predictions, top, second, selected scores and label ranks")
    print("mask hist positions correct prior_top1_different rank_hist_wrong median_log_odds max_log_odds mean_label_nll_scored count_scored")
    counts={}
    for mask in range(16):
        d=data["MATRIX",mask]
        for h in (["external","native"] if mask in (0,15) else ["external"]):
            q=[v for k,v in d.items() if k[0]==h]
            bad=[v for v in q if v[0]!=v[1]]
            scored=[x for x in q if len(x)>2]
            assert len(q)==480 and len(scored)==477
            delta=[v[3] for v in bad]
            nll=-statistics.mean(v[4] for v in scored)
            if h=="external":counts[mask]=(len(bad),nll)
            print(mask,h,len(q),len(q)-len(bad),sum(x[0]!=x[5] for x in scored),
                  sorted(Counter(x[2] for x in bad).items()),round(statistics.median(delta),7) if delta else "-",
                  round(max(delta),7) if delta else "-",round(nll,7),len(scored))
    assert counts[15][0]==47
    for name,row in fixed.items():
        for mask in (15,0):
            j=row["wrong"][0]
            pred,target,rank,gap,lp,*_=data["MATRIX",mask]["external",name,j]
            print("FIRST_DISAGREEMENT",name,mask,j,pred,target,rank,gap,math.exp(gap),"target_p",math.exp(lp))
    for bit,label in [(1,"dense"),(2,"out"),(4,"vocab"),(8,"kv")]:
        d=[counts[k|bit][0]-counts[k][0] for k in range(16) if not k&bit]
        lp=[counts[k|bit][1]-counts[k][1] for k in range(16) if not k&bit]
        print("OFF_TO_ON",label,"delta_wrong",d,statistics.mean(d),"mean_delta_history_nll",statistics.mean(lp))
    print("NLL here measures fit to an archived engine, never independent quality.")

if __name__=="__main__":main(Path(sys.argv[1]))
