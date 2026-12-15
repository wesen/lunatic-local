"""Match both steps and committed IDs, showing failures of each factorial control."""
from pathlib import Path
import runpy,sys
parse=runpy.run_path(str(Path(__file__).with_name("02-report.py")))["parse"]
s=parse(Path(sys.argv[1]))
assert len(s)==28
variants=["old","fixed"]
if len(sys.argv)>2:
    extra=parse(Path(sys.argv[2]))
    assert not set(s).intersection(extra) and len(extra)==12
    s.update(extra)
    variants+=["prompt","joint"]
for mode in ("forced","natural"):
    for v in variants:
        match=total=0
        failures=[]
        for slots in (2,8,64):
            steps,ids,_,size=s[mode,v,slots,64]
            ref,expected,_,old_size=s[mode,"old",slots,2048]
            assert size==old_size
            if v=="fixed":
                for cap in ([2048,4096] if slots<64 else [2048]):
                    assert s[mode,v,slots,cap][:2]==(ref,expected)
            for active,row in ids.items():
                obs=[x for x in steps if x[0]==active]
                want=[x for x in ref if x[0]==active]
                ok=row==expected[active] and obs==want
                total+=1
                match+=int(ok)
                if not ok:
                    idx=next((i for i,(x,y) in enumerate(zip(expected[active],row)) if x!=y),min(len(row),len(expected[active])))
                    failures.append((active,idx,expected[active][idx:],row[idx:]))
        print(mode,v,"matched_batches",match,"of",total,"mismatch(active,index,reference,observed)",failures)
        if v=="joint":assert match==total
