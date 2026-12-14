"""Use past results in every slot of a synthetic log. Require exactly zero change."""
import contextlib, io, runpy
from pathlib import Path
api=runpy.run_path(str(Path(__file__).with_name("04-reduce.py")))
p=Path("ttmp/2026/12/13/GB10-008--compact-draft-projections-for-inkling-on-gb10/scripts")
q=Path("ttmp/2026/12/13/GB10-012--inkling-prefill-and-long-context-release-checks/scripts")
lines=(p/"07-confirm.txt").read_text().splitlines()
parity=next(s for s in lines if "greedy summary: 5/5 exact" in s)
timing=next(s for s in lines if s.startswith("lunatic-local CUDA DFlash2 (bs=8, 128 tok,"))
parts={}
for c in ("\n"+(q/"06-final.txt").read_text()).split("\nCASE ")[1:]:
    hdr,body=c.split("\n",1)
    mode,n=hdr.split()
    parts[mode,n]="\n".join(s for s in body.splitlines() if s.startswith(("NIAH ","ANSWER ","FOLLOW ","Long-ctx")))
log="reused observations for a zero-difference check\n"
for k in ("serial","pair"):
    log+=f"DIRECT {k} --draft df2 --verify-parity\n{parity}\n"
for n in ("8192","31744"):
    log+=f"DIRECT serial --no-draft --niah {n}\n"+parts["plain",n]+"\n"
for j,k in enumerate(api["order"],1):
    log+=f"DIRECT {k} --draft df2 --iters 128\n{timing}\n"
    for n in ("8192","31744"):
        log+=f"DIRECT {k} --draft df2 --niah {n}\n"+parts["df2",n]+"\n"
    for task,name in (("short","2"),("types","types")):
        log+=f"HTTP {j} {k} {task}\n"+(p/f"07-{name}-compact.txt").read_text()+f"\nENDHTTP {j} {k} {task}\n"
out=io.StringIO()
with contextlib.redirect_stdout(out):
    api["direct"](log)
    api["http"](log)
rates=[s for s in out.getvalue().splitlines() if s.startswith("RATE")]
assert len(rates)==7 and all(" gain_pct 0.0 " in r for r in rates)
print("SYNTHETIC CONTROL ONLY\n"+"\n".join(rates))
try:
    with contextlib.redirect_stdout(out):
        api["direct"](log.replace("FOLLOW pos=31894","FOLLOW pos=31893",1))
except AssertionError:
    print("Mismatched final position rejected")
else:
    raise AssertionError("position mismatch undetected")
