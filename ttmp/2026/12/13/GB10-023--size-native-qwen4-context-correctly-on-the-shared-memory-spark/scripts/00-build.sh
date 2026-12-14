#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
date -u
r=crates/cuda/src/runtime.rs
q=crates/cuda/src/qwen4_runner.rs
test ! -e "$r.gb23" && test ! -e "$q.gb23"
sha256sum "$r" "$q" crates/cli/src/bin/perf_qwen4_cuda.rs
cp "$r" "$r.gb23"
cp "$q" "$q.gb23"
trap 'mv "$r.gb23" "$r"; mv "$q.gb23" "$q"; touch "$r" "$q"' EXIT
python3 "$here/00-observe.py"
sha256sum "$r" "$q"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build --locked -p lunatic-local --no-default-features --features cuda --bin perf_qwen4_cuda
cp target/debug/perf_qwen4_cuda "$here/perf-$2"
sha256sum "$here/perf-$2"
date -u
