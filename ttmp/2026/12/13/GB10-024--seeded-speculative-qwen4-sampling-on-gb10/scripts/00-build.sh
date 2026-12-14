#!/bin/bash
# Build the same temporary binary before and after each change.
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
p=crates/cli/src/bin/perf_qwen4_cuda.rs
test ! -e "$p.24"
cp "$p" "$p.24"
trap 'mv "$p.24" "$p"; touch "$p"' EXIT
sha256sum "$p" crates/cuda/src/{qwen4_runner,qwen4_dflash2,params}.rs crates/cuda/cu/{inkling2_mtp,qwen4_dflash2}.cu
python3 - "$p" "$here" <<'PY'
from pathlib import Path
import hashlib, json, sys
p,d=map(Path,sys.argv[1:])
t=Path("ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/inputs.json")
assert hashlib.sha256(t.read_bytes()).hexdigest()=="394ae5f1a969e366246367178eaffa8dd6b5e6c82434c8e2ae51506beb522f51"
data=json.loads(t.read_bytes())
(d/'request.txt').write_text(data["fixtures"][data["saturation"]]["messages"][0]["content"])
s=p.read_text()
i=s.index('        if verify_parity {')
j=s.index('        if pp_len > 0 {',i)
p.write_text(s[:i]+(d/'00-probe.rs').read_text()+'\n'+s[j:])
PY
sha256sum "$p" "$here/request.txt"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build -p lunatic-local --locked --no-default-features --features cuda --bin perf_qwen4_cuda --bin lunatic-local
cp target/debug/perf_qwen4_cuda "$here/probe-$2"
sha256sum "$here/probe-$2" target/debug/lunatic-local
date -u
