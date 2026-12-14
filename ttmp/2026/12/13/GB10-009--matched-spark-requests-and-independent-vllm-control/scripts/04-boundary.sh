#!/bin/bash
# The three variants share the binary entry point and use disposable, restored source patches.
set -euo pipefail
date -u
home=$PWD
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
a=crates/cuda/src/runner.rs
b=crates/cli/src/bin/perf_inkling.rs
test ! -e "$a.gb9" && test ! -e "$b.gb9" || exit 1
sha256sum "$a" "$b"
cp "$a" "$a.gb9"
cp "$b" "$b.gb9"
trap 'mv "$a.gb9" "$a"; mv "$b.gb9" "$b"; touch "$a" "$b"' EXIT
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
for mode in normal eight plain; do
    echo "POLICY $mode"
    cp "$a.gb9" "$a"
    cp "$b.gb9" "$b"
    python3 "$here/04-boundary.py" "$mode"
    sha256sum "$a" "$b"
    /home/manuel/.cargo/bin/cargo build --locked --no-default-features --features cuda --bin perf_inkling
    sha256sum target/debug/perf_inkling
    date -u
    INK_LOG_SPEC=1 target/debug/perf_inkling --model /home/manuel/data/inkling/models/Inkling-2-Mini --draft "$home/df2" --ctx 32768 --tp 1
done
date -u
