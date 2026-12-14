#!/bin/bash
# Native test matrix. Pass "embedding" to reproduce the architecture assumptions only.
set -euo pipefail
cd "$1"
test -f .probe-root
date -u
cargo=/home/manuel/.cargo/bin/cargo
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
sha256sum crates/cuda/tests/{qsc_parity,flint_kernels,tp_comm,kernels_smoke}.rs
if test "$2" = embedding; then
  "$cargo" test --no-fail-fast --locked -p cuda --features cuda --test qsc_parity --test flint_kernels --test tp_comm -- embedded --test-threads=1
else
  "$cargo" test --no-fail-fast --locked -p cuda --features cuda -- --test-threads=1
fi
date -u
