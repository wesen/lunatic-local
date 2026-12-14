#!/usr/bin/env python3
"""Count outcomes separately per Cargo invocation group. The groups overlap."""
from pathlib import Path
import collections, gzip, hashlib, re, sys
for filename in sys.argv[1:]:
    p=Path(filename)
    b=gzip.decompress(p.read_bytes()) if p.suffix==".gz" else p.read_bytes()
    lines=b.decode().splitlines()
    print("TRACE",p.name,hashlib.sha256(b).hexdigest())
    print("SOURCE",*lines[1:3])
    counts=collections.defaultdict(lambda:[0,0,0])
    failures=[]
    phase=None
    for line in lines:
        if line.startswith("SUITE "):
            phase=line.split()[1]
            assert phase not in counts
            counts[phase]
        if line.startswith("test result:"):
            m=re.match(r"test result: (?:ok|FAILED)\. (\d+) passed; (\d+) failed; (\d+) ignored;",line)
            assert m and phase, line
            counts[phase]=[x+int(y) for x,y in zip(counts[phase],m.groups())]
        if line.startswith("error: test failed, to rerun pass "):
            failures.append(line.split("pass ",1)[1])
    assert list(counts)==["portable","model","default","api","default-tests"]
    rc=int(p.with_name(p.name.split(".txt")[0]+".rc").read_text())
    print("EXIT",rc)
    for name,values in counts.items():
        print("SUITE",name,"passed",values[0],"failed",values[1],"ignored",values[2])
    print("FAILED_TARGETS",failures)
    assert (rc==0)==(not failures)
    assert counts["api"][0] and counts["default-tests"][0]
