#!/usr/bin/env python3
"""Which position should be allowed to replace the initial seven proposals?"""
import runpy
from pathlib import Path
mod=runpy.run_path(str(Path(__file__).parent/"02-replay.py"))
rounds,score,periods=map(mod.get,("rounds","score","periods"))

def propose(h,p,x,mode,vocab=248320):
    pred=[h[-1]]
    for i in range(15):
        a,b,c=h[i-p],h[i-2*p],h[i-3*p]
        const=a==b==c
        cycle=a==c and a!=b
        d=2*a-b
        slope=a!=b and a-b==b-c and 0<=d<vocab
        if i<7 and not (const and 'k' in mode or cycle and 'c' in mode or slope and 'd' in mode or 'a' in mode):
            y=x[i+1]
        else:y=b if cycle else d if slope else a
        pred.append(y)
    return pred

if __name__=="__main__":
    data=list(rounds())
    for span in (16,32,64):
        period=[list(periods(h,span)) for h,x,y in data]
        for frac in (.5,.625,.75,.8125,.875):
            hit=[(h,x,y,p) for (h,x,y),possible in zip(data,period) if len(x)>=8 and (p:=next((p for n,p in possible if n>=frac*span),None))]
            for mode in ("","k","kc","kd","d","cd","kcd","a"):
                for agree in [0,4,5,6]:
                    gains=[]
                    for h,x,y,p in hit:
                        candidate=propose(h,p,x,mode)
                        if sum(a==b for a,b in zip(candidate[1:8],x[1:8]))>=agree:
                            gains.append(score(candidate,y)-score(x,y))
                    print(span,frac,mode or "tail",agree,len(gains),sum(gains),sum(z>0 for z in gains),sum(z<0 for z in gains))
