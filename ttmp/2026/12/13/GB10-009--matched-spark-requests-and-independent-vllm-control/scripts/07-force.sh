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
test ! -e "$a.gb9force" && test ! -e "$b.gb9force" || exit 1
sha256sum "$a" "$b" "$here/03-ids.txt"
cp "$a" "$a.gb9force"
cp "$b" "$b.gb9force"
trap 'mv "$a.gb9force" "$a"; mv "$b.gb9force" "$b"; touch "$a" "$b"' EXIT
python3 "$here/07-force.py"
sha256sum "$a" "$b"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build --locked --no-default-features --features cuda --bin perf_inkling
sha256sum target/debug/perf_inkling
INK_LOG_SPEC=1 target/debug/perf_inkling --model /home/manuel/data/inkling/models/Inkling-2-Mini --draft "$home/df2" --ctx 32768 --tp 1
date -u
