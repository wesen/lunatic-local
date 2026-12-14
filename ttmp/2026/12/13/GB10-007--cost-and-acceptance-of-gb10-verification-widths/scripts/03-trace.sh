#!/bin/bash
# From the Spark workspace parent. The patch is only for an isolated, idle source tree.
set -euo pipefail
date -u
home=$PWD
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
a=crates/cuda/src/runner.rs
b=crates/cli/src/bin/perf_inkling.rs
test ! -e "$a.gb7" && test ! -e "$b.gb7" || exit 1
sha256sum "$a" "$b" "$here/03-prompts.txt"
cp "$a" "$a.gb7"
cp "$b" "$b.gb7"
trap 'mv "$a.gb7" "$a"; mv "$b.gb7" "$b"; touch "$a" "$b"' EXIT
python3 "$here/03-trace.py" "$2"
sha256sum "$a" "$b"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build --locked --no-default-features --features cuda --bin perf_inkling
sha256sum target/debug/perf_inkling
INK_LOG_SPEC=1 target/debug/perf_inkling --model /home/manuel/data/inkling/models/Inkling-2-Mini --draft "$home/df2" --ctx 32768 --tp 1
date -u
