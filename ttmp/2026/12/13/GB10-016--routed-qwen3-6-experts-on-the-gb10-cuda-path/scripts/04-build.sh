#!/bin/bash
# Build just CUDA and the CLI in the isolated archive, including the existing GGUF input probe.
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
sha256sum Cargo.lock crates/{cuda/Cargo.toml,model/src/qwen35.rs,cuda/src/{qwen35,engine,qsc_cuda,flint,params}.rs,cuda/cu/flint_ops.cu,serve/src/lib.rs}
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
cargo=/home/manuel/.cargo/bin/cargo
"$cargo" build --locked -p lunatic-local --no-default-features --features cuda --bin perf_qwen35 --bin lunatic-local --bin perf_flint
sha256sum target/debug/{perf_qwen35,lunatic-local,perf_flint}
date -u
