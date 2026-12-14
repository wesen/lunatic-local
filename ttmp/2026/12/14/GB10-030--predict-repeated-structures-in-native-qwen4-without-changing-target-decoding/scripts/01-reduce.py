#!/usr/bin/env python3
"""Require complete target ID equality, aligned prompts and the expected case order."""
from pathlib import Path
import runpy,sys,hashlib
here=Path(__file__).resolve().parent
day=here.parents[2]
read=runpy.run_path(str(day/"13"/"GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10"/"scripts/03-analysis.py"))["read"]

def compare(paths):
    plain=read(here/"00-plain.txt")["base"]["plain"]
    base=read(here/"00-base.txt")["base"]["draft"]
    for path in paths:
        print("FILE",path.name,hashlib.sha256(path.read_bytes()).hexdigest())
        for key,entries in read(path).items():
            for kind,cases in entries.items():
                if len(cases)>2:assert list(cases)==list(plain)
                total=0
                for name,(ids,out,v,r,a,d) in cases.items():
                    inp,ref,pt,*_=plain[name]
                    assert ids==inp,name
                    if len(out)==len(ref):
                        assert out==ref,(name,next(i for i,(a,b) in enumerate(zip(out,ref)) if a!=b))
                    else:
                        assert len(out)==8192 and name=="structured"
                        p=here.parents[1]/"GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks"/"scripts/03-public.txt"
                        assert [ids,out]==list(read(p)["baseline"]["plain"]["structured"][:2])
                    total+=len(out)
                    rate=(len(out)-1)/v
                    t=base[name][2]
                    print(key,kind,name,"equal",len(out),"tg",round(rate,4),
                          "vs_baseline_pct",round(100*(t/v-1),3) if len(out)==len(ref) else "NA",
                          "rounds",r,"accepted",a,"proposed",d,
                          "tokens_per_round",round((len(out)-1)/r,3) if r else "NA",
                          "ms_per_round",round(1000*v/r,3) if r else "NA")
                print("MATCH",key,kind,len(cases),"sequences",total,"IDs")

if __name__=="__main__":compare(map(Path,sys.argv[1:]))
