"""Inject impossible views into the offline interpreter. Run from the repo root."""
import json, subprocess, tempfile
from pathlib import Path

valid=dict(width=8,position=11,next_position=14,matched=2,produced=3,
           retained_inputs=3,delivered=3,elapsed_us=20,control_ns=100)
changes=[dict(delivered=1),dict(retained_inputs=4),dict(matched=0),dict(delivered=4),
         dict(next_position=15),dict(width=2),dict(produced=0),dict(delivered=-1)]
with tempfile.TemporaryDirectory() as d:
    artifact=Path(d)/"diagnostics.json"
    artifact.write_bytes(subprocess.check_output(["node","tools/decoding-compiler/programs.mjs",
        "tools/decoding-compiler/programs/diagnostics.ts"]))
    for change in changes:
        line="TRACE "+json.dumps({"rounds":[valid,dict(valid,**change)]})+"\n"
        stats=json.loads(subprocess.check_output(["cargo","run","-q","--locked","--offline",
            "-p","inference-programs","--example","replay","--",str(artifact)],input=line.encode()))
        abnormal=change!=dict(delivered=1)
        assert stats["captures"]==int(abnormal) and stats["queued"]==2*int(abnormal)
        assert stats["counts"].get("anomalies",{}).get("0",0)==int(abnormal)
        print(change,"captures",stats["captures"],"queued",stats["queued"])
