#!/usr/bin/env python3
"""Exercise the transcript checks on synthetic counters, including two required rejections."""
from pathlib import Path
import subprocess,sys,tempfile
here=Path(__file__).resolve().parent
rows=[]
for s in (2,8,64):
    for mode,chunk in (("old",2048),("fixed",2048),("fixed",64)):
        old=mode=="old"
        taps=1024 if old else max(64,s*16)
        size=1800000000
        if not old:
            size-=next(int(l.split()[-1]) for l in (here/"00-rows.txt").read_text().splitlines() if l.startswith(f"{s} "))
        space=max(chunk,taps)
        rows+=[f"TRIAL {mode} {s} {chunk}",f"ALLOC {s} {chunk} {space} {space} {taps} {min(taps,256)} {size}"]
        for b in ([s] if s<64 else [5,9,16,32,64]):
            rows.extend(f"CHECK {b} {w} {p} [2]" for p,w in enumerate([8,16,8],47))
            rows.append(f"IDS {b} [3,2,2,2]")
with tempfile.TemporaryDirectory(dir=here) as directory:
    p=Path(directory)/"example"
    def test(data,ok):
        p.write_text("\n".join(data))
        result=subprocess.run([sys.executable,here/"03-compare.py",p],capture_output=True,text=True)
        assert (result.returncode==0)==ok,result.stderr
        if ok:print("OK",len(result.stdout.splitlines()))
        else:print("REJECTED",result.stderr.splitlines()[-1])
    test(rows,True)
    test(rows[:-1]+["IDS 64 [3,3,3,3]"],False)
    test([l.replace("ALLOC 8 64 128","ALLOC 8 64 64") for l in rows],False)
