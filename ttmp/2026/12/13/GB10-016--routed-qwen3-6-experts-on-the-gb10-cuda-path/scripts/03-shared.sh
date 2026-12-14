#!/bin/bash
# Confirm that moving the expert launches leaves Flint and the existing QSC ABI consistent.
set -euo pipefail
cd "$1"
test -f .probe-root
date -u
sha256sum crates/cuda/cu/flint_ops.cu crates/cuda/src/flint.rs crates/cuda/src/params.rs crates/cuda/src/qsc_cuda.rs
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 LUNATIC_REQUIRE_GPU=1
cargo=/home/manuel/.cargo/bin/cargo
"$cargo" --version
"$cargo" test --locked -p cuda --features cuda --test flint_kernels --test tp2_flint_parity --test qsc_parity -- --nocapture --test-threads=1
date -u
