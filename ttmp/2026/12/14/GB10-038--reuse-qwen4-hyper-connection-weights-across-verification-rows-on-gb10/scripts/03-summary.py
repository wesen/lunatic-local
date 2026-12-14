"""Apply the original two-order estimator to the compiled one-row and tiled paths."""
from pathlib import Path
import runpy,sys
s=Path(__file__).parent
data=(s/(sys.argv[1] if len(sys.argv)>1 else "03-test.txt")).read_text()
rows=runpy.run_path(str(s/"02-rank.py"))["parse"](data.splitlines())
assert len(rows)==16
assert "test result: ok. 15 passed; 0 failed;" in data
assert data.count("ERROR SUMMARY: 0 errors")==2 and data.count("RACECHECK SUMMARY: 0 hazards displayed (0 errors, 0 warnings)")==1
total=0
for mode in ("stream","hot"):
    for m in (1,4,8,16):
        names=["base","tile" if m>=8 else "single"]
        times=[]
        for name in names:
            (r0,l0,x),(r1,l1,y)=(rows[mode,m,name][i] for i in [0,1])
            assert (r0,l0)==(r1,l1)
            times.append([x,y])
            total+=2*42112*m
        (a,b),(c,d)=times
        print(mode,m,names[1],"regs",r0,"local",l0,"base",(a+b)/2,"native",(c+d)/2,
              "saved_us",(a+b-c-d)/2,"ratios",a/c,b/d,"overall",(a+b)/(c+d))
print("TOTAL bitwise equal partials",total)
