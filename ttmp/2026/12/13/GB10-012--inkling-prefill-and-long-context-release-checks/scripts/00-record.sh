#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
date -u
cargo=/home/manuel/.cargo/bin/cargo
src=crates/cli/src/bin/perf_inkling.rs
bin=target/release/perf_inkling
sha256sum "$src" "$bin"
test ! -e "$src.gb12" && test ! -e "$bin.gb12" || exit 1
cp "$src" "$src.gb12"
cp "$bin" "$bin.gb12"
trap 'mv "$src.gb12" "$src"; touch "$src"; mv "$bin.gb12" "$bin"' EXIT
python3 "$here/00-record.py"
"$cargo" build --locked --release --no-default-features --features cuda --bin perf_inkling
cp "$bin" "$here/trace"
sha256sum "$src" "$here/trace"
date -u
