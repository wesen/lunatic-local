#!/bin/bash
# Patch a fresh isolated tree with the changes including the grouped kernel.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
date -u
sha256sum crates/cuda/cu/inkling2_norm_res.cu crates/cuda/src/runner.rs
python3 "$here/04-apply.py"
sha256sum crates/cuda/cu/inkling2_norm_res.cu crates/cuda/src/runner.rs
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
time /home/manuel/.cargo/bin/cargo build --locked --no-default-features --features cuda --bin perf_inkling --bin lunatic-local
sha256sum target/debug/{perf_inkling,lunatic-local}
date -u
