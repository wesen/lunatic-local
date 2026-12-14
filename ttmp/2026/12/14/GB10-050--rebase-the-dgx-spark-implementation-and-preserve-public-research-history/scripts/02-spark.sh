#!/bin/bash
# Both trees are newly extracted Git archives. The active code is recorded separately.
set -euo pipefail
tree=$1
cd "$tree"
test -f .probe-root
date -u
cat .probe-root
uname -m
/usr/local/cuda/bin/nvcc --version
cargo=/home/manuel/.cargo/bin/cargo
"$cargo" --version
sha256sum Cargo.{toml,lock} crates/{cli/src/bin/perf_inkling.rs,cuda/src/{qwen4*.rs,engine.rs,qsc_cuda.rs,runner.rs,flint.rs,qwen35.rs},serve/src/{lib.rs,http.rs},cuda/cu/{qwen4_*.cu,flint_ops.cu}}
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
opts=(--locked --no-default-features --features cuda)
bins=(--bin lunatic-local --bin perf_inkling --bin perf_qwen35 --bin perf_flint --bin perf_qwen4 --bin perf_qwen4_cuda)
time "$cargo" build "${opts[@]}" -p lunatic-local "${bins[@]}"
time "$cargo" test "${opts[@]}" -p cuda -p serve --no-run
sha256sum target/debug/{lunatic-local,perf_inkling,perf_qwen35,perf_flint,perf_qwen4,perf_qwen4_cuda}
date -u
