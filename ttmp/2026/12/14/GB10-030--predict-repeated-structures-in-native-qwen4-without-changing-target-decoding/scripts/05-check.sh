#!/bin/bash
# Check the production CLI and avoid timing graph capture as steady-state performance.
set -euo pipefail
date -u
cd "$1"; test -f .probe-root
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build --locked -p lunatic-local --no-default-features --features cuda --bin perf_qwen4_cuda
sha256sum crates/cli/src/bin/perf_qwen4_cuda.rs crates/cuda/src/qwen4_runner.rs target/debug/perf_qwen4_cuda
for flag in --verify-sampled --verify-parity; do
    echo "MODE $flag"
    target/debug/perf_qwen4_cuda --model ../weights/q4 --draft ../weights/draft --ctx 16384 --chunk 4096 "$flag"
done
date -u
