#!/bin/bash
# Work in a disposable tree. Restore the two injected sources even after a failed trial.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
date -u
for f in runner qwen4_dflash2; do
    test ! -e "crates/cuda/src/$f.rs.g5"
    cp "crates/cuda/src/$f.rs" "crates/cuda/src/$f.rs.g5"
done
trap 'for f in runner qwen4_dflash2; do mv "crates/cuda/src/$f.rs.g5" "crates/cuda/src/$f.rs"; touch "crates/cuda/src/$f.rs"; done' EXIT
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
python3 "$here/05-probe.py" "../$2" "$3"
sha256sum crates/cuda/src/{runner,qwen4_dflash2}.rs
/home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --lib gb10_trace_draft -- --nocapture --test-threads=1
cd "../$2"
sha256sum *.bin
cd - >/dev/null
date -u
