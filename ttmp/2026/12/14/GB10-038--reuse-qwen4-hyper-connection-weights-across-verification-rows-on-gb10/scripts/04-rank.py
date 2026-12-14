"""Compare identical one-row projections at each unroll, process and trial order."""
from pathlib import Path
from statistics import fmean
import runpy,sys

parse=runpy.run_path(str(Path(__file__).with_name("02-rank.py")))["parse"]
_,first,second=Path(sys.argv[1]).read_text().split("TRIAL ")
runs=[parse(part.splitlines()) for part in (first,second)]
assert [len(r) for r in runs]==[20,20]
for mode in ("stream","hot"):
    for m in (1,4):
        def collect(tag):
            r=[trial[mode,m,tag][i] for trial in runs for i in (0,1)]
            (reg,local),={(reg,local) for reg,local,_ in r}
            return reg,local,[us for _,_,us in r]
        _,_,base=collect("base")
        for tag in ["base","u1","u2","u4","u8"]:
            reg,local,times=collect(tag)
            print(mode,m,tag,"regs",reg,"local",local,"us",*times,"mean",fmean(times),
                  "ratios",*[round(a/b,5) for a,b in zip(base,times)],"overall",fmean(base)/fmean(times))
