#!/bin/bash
# Add the repository's own CUDA measurement tools without touching the running server.
set -euo pipefail
cd "$1"
test -f .probe-root
date -u
sha256sum crates/cli/src/bin/perf_{qwen4,qwen4_cuda,flint,qwen35}.rs
sha256sum target/release/{lunatic-local,perf_inkling}
cargo=/home/manuel/.cargo/bin/cargo
"$cargo" --version
"$cargo" metadata --no-deps --locked --format-version 1 |python3 -c 'import sys,json; print([t["name"] for p in json.load(sys.stdin)["packages"] for t in p["targets"] if t["name"].startswith("perf_")])'
time "$cargo" build --locked --release --no-default-features --features cuda --bin perf_qwen4_cuda --bin perf_qwen35 --bin perf_flint --bin perf_qwen4
sha256sum target/release/{lunatic-local,perf_inkling,perf_qwen4_cuda,perf_qwen35,perf_flint,perf_qwen4}
date -u
