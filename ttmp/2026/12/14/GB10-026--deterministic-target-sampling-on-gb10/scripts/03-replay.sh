#!/bin/bash
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
cd "$1"; test -f .probe-root
p=crates/cuda/tests/qwen4_kernels.rs
test ! -f "$p.26"; cp "$p" "$p.26"
trap 'mv "$p.26" "$p"; touch "$p"' EXIT
cat "$here"/03-replay.rs >> "$p"
sha256sum crates/cuda/cu/inkling2_mtp.cu "$p" "$here"/00-*.f32
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 LUNATIC_REQUIRE_GPU=1
/home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --test qwen4_kernels gb26_score_replay -- --nocapture --test-threads=1
date -u
