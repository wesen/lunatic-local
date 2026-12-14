#!/bin/bash
set -euo pipefail
date -u
cd "$1"
test -f .probe-root
sha256sum crates/cuda/{cu/qwen4_hc_ple.cu,src/qwen4_runner.rs,tests/qwen4_kernels.rs}
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 LUNATIC_REQUIRE_GPU=1
/home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --test qwen4_kernels -- --test-threads=1
date -u
