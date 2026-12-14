#!/usr/bin/env python3
"""Ablate each contribution to the extension. Last bit enables fallback to the original tail."""
from pathlib import Path
import runpy
s=runpy.run_path(str(Path(__file__).parent/"03-combine.py"))
for span in (16,32,64):
    for frac in (.625,.75,.8125):
        cnt=[0]*8
        for h,x,y in s['rounds']():
            if len(x)<8:continue
            p=next((p for m,p in s['periods'](h,span) if m>=span*frac),None)
            if not p: continue
            z=s['propose'](h,p,x,'k')
            for j in range(8):
                a=z[:8]
                for i in range(7,15):
                    l,m,n=h[i-p],h[i-2*p],h[i-3*p]
                    a.append(z[i+1] if j&1 and l-m==m-n or j&2 and l==n else (x[i+1] if j&4 and i+1<len(x) else l))
                cnt[j]+=s["score"](a,y)-s["score"](x,y)
        print(span,frac,cnt)
