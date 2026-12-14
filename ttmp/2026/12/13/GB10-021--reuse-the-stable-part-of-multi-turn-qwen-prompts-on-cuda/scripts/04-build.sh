#!/bin/bash
# Build the diagnostic with the original CUDA configuration. Leave public binaries intact.
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
stream=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/07-stream.py
python3 - "$stream" "$here/passage.txt" <<'PY'
from pathlib import Path
import runpy,sys
s=runpy.run_path(sys.argv[1])
p=s["background"]()
print("PROBE",len(p),s["sha"](p))
Path(sys.argv[2]).write_text(p)
PY
cd "$1"
test -f .probe-root
src=crates/cli/src/bin/perf_qwen35.rs
test ! -e "$src.orig21"
cp "$src" "$src.orig21"
trap 'mv "$src.orig21" "$src"; touch "$src"' EXIT
sha256sum "$src" crates/cuda/src/{qwen35,engine}.rs
python3 - "$here" "$src" <<'PY'
from pathlib import Path
import sys
d,p=map(Path,sys.argv[1:])
s=p.read_text()
for needle,fragment in [("        if do_niah {","04-history.rs"),("            let eq = cached_out","00-split.rs")]:
    assert s.count(needle)==1
    s=s.replace(needle,(d/fragment).read_text()+'\n'+needle)
p.write_text(s)
PY
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build --locked -p lunatic-local --no-default-features --features cuda --bin perf_qwen35
cp target/debug/perf_qwen35 "$here/probe-$2"
sha256sum "$src" "$here/probe-$2" "$here/passage.txt"
date -u
