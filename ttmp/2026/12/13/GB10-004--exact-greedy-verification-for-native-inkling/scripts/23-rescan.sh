#!/bin/bash
# Regenerate just the test binary with the updated loader. Compare with 22-sanitizer.txt.
set -euo pipefail
cd "$1"
test -f .probe-root
date -u
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
cargo=/home/manuel/.cargo/bin/cargo
san=/usr/local/cuda/bin/compute-sanitizer
"$san" --version
sha256sum crates/cuda/src/{runner,runtime}.rs
"$cargo" test --locked -p cuda --features cuda --lib gb10_gqa3 --no-run --message-format=json >.gb4-tests.json
bin=$(python3 - <<'PY'
import json
out=[r["executable"] for r in map(json.loads,open(".gb4-tests.json")) if r.get("executable") and r["target"]["name"]=="cuda"]
assert len(out)==1, out
print(out[0])
PY
)
sha256sum "$bin"
for tool in memcheck synccheck; do
    "$san" --tool "$tool" --error-exitcode 1 "$bin" gb10_gqa3 --test-threads=1 --nocapture
done
"$cargo" test --locked -p cuda --features cuda --test kernels_smoke -- --test-threads=1
date -u
