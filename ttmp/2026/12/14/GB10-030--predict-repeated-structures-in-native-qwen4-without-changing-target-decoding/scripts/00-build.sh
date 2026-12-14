#!/bin/bash
# Generate a disposable client from the exact saved verifier. No generated code enters crates.
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
base=$(realpath "$1/ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts")
cp "$base/00-build.sh" "$here/00-harness.sh"
python3 - "$base/00-probe.rs" "$here/00-probe.rs" "$1/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/inputs.json" <<'PY'
from pathlib import Path
import json,sys,hashlib
p,d,q=map(Path,sys.argv[1:])
s=p.read_text()
assert hashlib.sha256(q.read_bytes()).hexdigest()=="394ae5f1a969e366246367178eaffa8dd6b5e6c82434c8e2ae51506beb522f51"
for k in ["csv","sql"]:
    row=json.loads(q.read_text())["fixtures"]["scenario_structured_"+k]["messages"]
    assert len(row)==1 and row[0]["role"]=="user"
    (d.parent/(k+".txt")).write_text(row[0]["content"])
s=s.replace('            let mut prompts',r'''            let input=std::path::PathBuf::from(flag_str("--example").unwrap());
            let csv=std::fs::read_to_string(input.with_file_name("csv.txt"))?;
            let sql=std::fs::read_to_string(input.with_file_name("sql.txt"))?;
            let columns="Produce a fixed-width table of converted temperatures in increments of two degrees Celsius, from 0 through 200, with columns Celsius, Fahrenheit, Kelvin. Put one row per line. No commentary.";
            let events="Produce test events, one line per event. Start with event 1000. Use an incrementing sequence number, a source that repeats in the cycle east, north, west, south, and a timestamp in minutes from 09:00 advancing by five minutes per line. Do 80 lines. No commentary.";
            let mut prompts''')
i=s.index('                ("greedy"')
j=s.index('            ];',i)
s=s[:i]+'''                ("sql",sql.as_str(), Some((&cfg,seed)), 1024, false),
                ("csv",csv.as_str(), Some((&cfg,seed)), 1024, false),
                ("columns",columns,Some((&control,37)),1024,false),
                ("events",events,Some((&cfg,seed)),1024,false),
                ("code",code,Some((&cfg,seed)),512,false),
                ("prose",prose,Some((&cfg,seed)),512,false),
'''+s[j:]
s=s[:s.index('            let spec=run(')]+'''            run(&mut runner,if no_draft {"plain"} else {"draft"})?;
            return Ok(());
        }
'''
d.write_text(s)
PY
sha256sum "$base/00-probe.rs" "$here"/{00-probe.rs,sql.txt,csv.txt} "$1/crates/cuda/src/qwen4_runner.rs"
bash "$here/00-harness.sh" "$1" "$2"
date -u
