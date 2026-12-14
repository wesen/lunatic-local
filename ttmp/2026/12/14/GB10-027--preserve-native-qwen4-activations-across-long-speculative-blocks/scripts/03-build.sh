#!/bin/bash
# Keep pre-penalty source and input manifest pinned. Pass the extra field to the later runtime.
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
base=$(realpath "$1/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts")
sha256sum "$base"/00-{probe.rs,build.sh}
cp "$base/00-build.sh" "$here/00-build.sh"
python3 - "$base/00-probe.rs" "$here/00-probe.rs" <<'PY'
from pathlib import Path
import sys
p,d=map(Path,sys.argv[1:])
s=p.read_text()
assert s.count("min_p:0.0 }")==1 and s.count("min_p:0.05 }")==1
s=s.replace("min_p:0.0 }",'min_p:0.0, presence_penalty: if has("--penalty") { 1.0 } else { 0.0 } }')
s=s.replace("min_p:0.05 }",'min_p:0.05, presence_penalty: if has("--penalty") { -1.0 } else { 0.0 } }')
d.write_text(s)
PY
sha256sum "$here/00-probe.rs"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
(cd "$1"; /home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --lib verification_never_crosses)
bash "$here/00-build.sh" "$1" "$2"
date -u
