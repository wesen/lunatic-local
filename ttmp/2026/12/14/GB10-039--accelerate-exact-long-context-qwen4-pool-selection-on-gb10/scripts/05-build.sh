#!/bin/bash
set -euo pipefail
date -u
tree=$1
d=$(realpath "$(dirname "$0")")
test "$(cat "$tree/.probe-root")" = 0e1fd35ade61d0446b2851d993cd7cedf1ee51b6
mkdir -p "$d/.external"
sha256sum merge50/crates/cuda/cu/qwen4_qsa.cu "$d"/{05-native.py,01-bench.cu}
python3 "$d/05-native.py" merge50 >"$d/.external/control.cu"
/usr/local/cuda/bin/nvcc -arch=sm_121a -std=c++17 -O3 -I"$tree/crates/cuda/cu" -diag-suppress 177 \
    "$d/.external/control.cu" -o "$d/.external/control"
sha256sum "$d/.external/"control*
cd "$tree"
sha256sum crates/cuda/{src/qwen4_runner.rs,cu/qwen4_qsa.cu,tests/qwen4_kernels.rs}
cargo=/home/manuel/.cargo/bin/cargo
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
time "$cargo" test --locked --no-default-features --features cuda -p cuda --test qwen4_kernels --no-run
time "$cargo" build --release --locked -p lunatic-local --no-default-features --features cuda --bin lunatic-local --bin perf_qwen4_cuda
sha256sum target/release/{lunatic-local,perf_qwen4_cuda}
date -u
