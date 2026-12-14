#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
date -u
sha256sum crates/cuda/{src/qwen4_runner.rs,cu/qwen4_hc_ple.cu} crates/cli/src/bin/perf_qwen4_cuda.rs
if [[ "$2" == first ]]; then
    python3 "$here/00-extend.py"
    python3 "$here/02-rows.py"
fi
sha256sum crates/cuda/{src/qwen4_runner.rs,cu/qwen4_hc_ple.cu} crates/cli/src/bin/perf_qwen4_cuda.rs
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build -p lunatic-local --locked --no-default-features --features cuda --bin perf_qwen4_cuda --bin lunatic-local
cp target/debug/perf_qwen4_cuda "$here/expanded"
sha256sum "$here/expanded" target/debug/lunatic-local
date -u
