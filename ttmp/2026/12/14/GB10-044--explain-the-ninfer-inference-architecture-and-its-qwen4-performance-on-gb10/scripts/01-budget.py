#!/usr/bin/env python3
"""Recompute quantities from the pinned tables. No GPU or network access."""
from pathlib import Path
from fractions import Fraction
from hashlib import sha256
import re, math
here=Path(__file__).resolve().parent
raw=(here/".source/measurements.md.src").read_bytes()
assert sha256(raw).hexdigest()=="3e5c07360b52dc273bdc2dab51633c048d4bad3883168d648090e73b11a80a95"
lines=raw.decode().splitlines()

def row(n):
    fields=lines[n-1].strip().strip("|").split("|")
    def parse(s):
        v=s.strip().split(" ± ")[0].replace(",","").rstrip("%").rstrip("×")
        try:return float(v)
        except ValueError:return v
    return [parse(s) for s in fields]
assert row(257)[0:2]==[1,723902] and row(114)[0]==1 and row(224)[0]=="AIME26 #15"
print("PASS pinned table schema, row numbers and digest")
for name,index in [("JSONL",114),("edit",125)]:
    for i in range(index,index+6):
        c,steady,r,s,b,t,a,n,d=row(i)
        assert c==2**(i-index)
        print("WAVE",name,int(c),"steady",r,"wave",n/d,"per_user_wave",n/d/c,
              "one_request_yield" if c==1 else "yield_unavailable",
              n/b if c==1 else "-","step_ms",t,"accept_pct",a)
for i in range(257,261):
    c,n,d,req,r,batch,rounds,t,a=row(i)
    assert abs(n/d-r)<=.05 # printed to tenths
    print("CORPUS",int(c),"tok_s",n/d,"wall_s",d,"mean_batch",batch,"steps_at_requested_batch",rounds)
    if c==1:
        rate=n/d
        y=n/rounds
        print("SINGLE",y,t,"ms_including_residual",1e3*d/rounds,
              "step_s",rounds*t/1e3,"residual_s",d-rounds*t/1e3,
              "residual_s_half_rounding",rounds*.005/1e3+.005,
              "attempts_estimate",(y-1)*100/a)
    if c==8:print("SCALE8",n/d/rate,"time_ratio",row(257)[2]/d)
for i in range(223,230):
    name,n,length,r,t,a,u=row(i)
    print("PHASE",name,int(n),length,r,t,a,u,"ratio_of_means",u*1000/t)
for i in range(176,180):
    pre,pp,ttft,tps,lat,a,win=row(i)
    pre0,pp0,ttft0,base,lat0=row(i+9)
    assert pre0==pre
    print("CONTEXT",int(pre),"df2_pp",pp,"df2_ttft",ttft,"mtp0",base,
          "df2",tps,"decode_ratio",tps/base,"mean_step_ratio",lat/lat0,"mean_yield",win)
q4=248320*2048*(Fraction(1,2)+Fraction(2,64))
dense=248320*7*4
keys=(248320//128)*16*7*8
print("Q4",int(q4),"bytes","one_stream_at_235.77_ms",float(q4)/235.77e6,
      "groups",248320//128,"dense_f32_scores_bytes",dense,"partial_u64_bytes",keys)
assert 248320%128==0
local=here.parents[2]/"13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts"
summary=(local/"10-summary.txt").read_text()
m=re.search(r"^SUMMARY requests 75 totals \[15715, 776377, (\d+)\] elapsed ([\d.]+)",summary,re.M)
n,d=int(m[1]),float(m[2])
print("LOCAL",n,d,n/d,"factor_needed",rate*d/n,"seconds_to_save",d-n/rate)
for t in [row(257)[7],row(224)[4],row(225)[4],row(114)[5]]:
    print("ISORATE","step_ms",t,"required_delivered",rate*t/1000,"at_local_rate",n*t/(d*1000))
# Probability law of a proposal with exact target marginal. Two tokens are enough to
# represent both a surplus and a deficit; a third tests a missing draft candidate.
def exact(p,q):
    common=[min(a,b) for a,b in zip(p,q,strict=True)]
    residual=[a-x for a,x in zip(p,common)]
    mass=sum(residual)
    if mass:correction=[x/mass for x in residual]
    else:correction=p
    assert sum(p)==sum(q)==1
    assert all(x+mass*z==a for a,x,z in zip(p,common,correction))
    return sum(common),correction
p=list(map(Fraction,["3/5","3/10","1/10"]))
q=list(map(Fraction,["1/2","1/2","0"]))
acc,corr=exact(p,q)
assert exact(p,p)[0]==1 and exact(p,[1,0,0])[0]==p[0]
print("LAW",acc,corr,"argmax_match",max(p),"independent_agreement",sum(x*y for x,y in zip(p,q)))
