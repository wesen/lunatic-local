#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
bash "$here/00-freeze.sh" "$1" after
cd "$1"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build -p lunatic-local --locked --no-default-features --features cuda --bin lunatic-local --bin perf_qwen35
sha256sum target/debug/{lunatic-local,perf_qwen35}
# Keep these executables available even when the new MoE variant compiles.
mkdir "$here/build"
cp target/debug/{lunatic-local,perf_qwen35} "$here/build/"
date -u
