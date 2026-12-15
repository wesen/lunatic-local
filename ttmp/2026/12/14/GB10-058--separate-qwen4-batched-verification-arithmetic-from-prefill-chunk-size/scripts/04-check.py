"""Use the original default as the only reference for both reduction phases."""
from pathlib import Path
import runpy,sys
alg=runpy.run_path(str(Path(__file__).with_name("02-report.py")))
old,new=[alg["parse"](Path(p)) for p in sys.argv[1:]]
assert len(old)==28 and len(new)==22
s={k:v for k,v in old.items() if k[1]=="old"}
s.update({k:v for k,v in new.items() if not k[0].startswith("len")})
alg["check"](s)
for n in (65,512,513):
    ref=new["len"+str(n),"old",2,2048]
    got=new["len"+str(n),"fixed",2,n]
    assert ref[:2]==got[:2] and ref[3]==got[3]
    print("BOUNDARY",n,"hc_bytes",got[2],"returned_ids",2*len(got[1][2]),"match",True)
