#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
tree=$1
date -u
test -f "$tree/.probe-root"
test -f merge50/.probe-root
mkdir -p "$d/.external"
python3 "$d/03-native.py" merge50 > "$d/.external/native.cu"
/usr/local/cuda/bin/nvcc -arch=sm_121a -std=c++17 -O3 -I"$tree/crates/cuda/cu" -diag-suppress 177 \
    "$d/.external/native.cu" -o "$d/.external/native"
sha256sum "$d"/{01-bench.cu,03-native.py,.external/native.cu,.external/native}
cd "$tree"
cat .probe-root
sha256sum crates/cuda/{src/qwen4_runner.rs,cu/qwen4_hc_ple.cu,tests/qwen4_kernels.rs}
cargo=/home/manuel/.cargo/bin/cargo
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
time "$cargo" test --locked --no-default-features --features cuda -p cuda --test qwen4_kernels --no-run
time "$cargo" build --locked --release -p lunatic-local --no-default-features --features cuda --bin perf_qwen4_cuda --bin lunatic-local
sha256sum target/release/{lunatic-local,perf_qwen4_cuda}
date -u
