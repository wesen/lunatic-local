#!/bin/bash
# Run in the parent of an isolated work tree. This stage compiles both clients.
set -euo pipefail
cd "$1"
test -f .probe-root
date -u
sha256sum crates/cuda/{src/{qwen4_config,qwen4_runner,qwen4_dflash2,params}.rs,cu/{qwen4_common.cuh,qwen4_dflash2.cu,inkling2_mtp.cu}}
cargo=/home/manuel/.cargo/bin/cargo
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
"$cargo" test --locked -p cuda --features cuda --lib qwen4_config -- --nocapture
"$cargo" build --locked --no-default-features --features cuda --bin perf_inkling --bin lunatic-local
date -u
