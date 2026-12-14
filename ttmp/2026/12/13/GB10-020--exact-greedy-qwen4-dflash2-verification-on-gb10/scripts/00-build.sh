#!/bin/bash
# From the isolated root using the multi release tree.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
date -u
p=crates/cli/src/bin/perf_qwen4_cuda.rs
bin=target/release/perf_qwen4_cuda
sha256sum "$p" "$bin" crates/cuda/src/{qwen4_runner,qwen4_weights}.rs
test ! -e "$p.20"
cp "$p" "$p.20"
cp "$bin" "$bin.20"
trap 'mv "$p.20" "$p"; touch "$p"; mv "$bin.20" "$bin"' EXIT
python3 "$here/00-extend.py"
sha256sum "$p"
/home/manuel/.cargo/bin/cargo build -p lunatic-local --release --locked --no-default-features --features cuda --bin perf_qwen4_cuda
cp "$bin" "$here/expanded"
sha256sum "$here/expanded"
date -u
