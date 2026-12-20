"""Run in the extracted 46f3d82 archive root with GB10-028, 034 and 041 present."""
import runpy, numpy as np, pathlib
p=pathlib.Path('ttmp/2026/12/14')
m=runpy.run_path(str(next(p.glob('GB10-041*/scripts/00-model.py'))))
t4,t8=m['costs']()
groups=m["api"]["read"](next(p.glob("GB10-034*/scripts/00-record.txt")))
for name in ("fit","test","beyond"):
 d=m['read'](groups[name])
 n=d["n"]; H=d["ema"]>=2.15; s=d["extra"]
 if name=="fit":
  simple=m["fit"](s,n,t4,t8)
  cuts=[m["fit"](s[g],n[g],t4,t8) for g in (~H,H)]
  print("cuts",simple,cuts)
 simple8=s>=simple
 cond8=s>=np.where(H,cuts[1],cuts[0])
 print("set",name,len(n),"decisions changed vs simple",np.sum(cond8!=simple8))
 for k,dec in [('history',H),('simple',simple8),('conditional',cond8),('oracle',n>4)]:
  T=np.where(dec,t8,t4).sum(); N=np.where(dec,n,np.minimum(n,4)).sum()
  rate=N/T*1000.
  if k=='history': base=rate
  print(k,dec.sum(),N,round(rate,4),round((rate/base-1)*100,4), "break even added ms/round",round((N*1000/base-T)/len(n),5))
