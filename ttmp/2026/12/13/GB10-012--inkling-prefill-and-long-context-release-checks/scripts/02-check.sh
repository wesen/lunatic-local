#!/bin/bash
# Start on the original release build tree. Preserve the original control binary.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
root=$PWD
test -f "$1/.probe-root"
tool=$1/target/release/perf_inkling
date -u
sha256sum "$tool" "$1/crates/cli/src/bin/perf_inkling.rs"
if ! test -e "$here/old"; then cp "$tool" "$here/old"; fi
args=(--model /home/manuel/data/inkling/models/Inkling-2-Mini --ctx 32768 --tp 1 --no-draft --pp 8192)
echo CONTROL
INK_NO_PREFIX_CACHE=1 "$here/old" "${args[@]}"
cd "$1"
cargo=/home/manuel/.cargo/bin/cargo
"$cargo" build --locked --release --no-default-features --features cuda --bin perf_inkling
cd "$root"
bash "$here/00-record.sh" "$1"
echo NEW
bash "$here/01-long.sh" "$1"
echo NEW-NOCACHE
INK_NO_PREFIX_CACHE=1 "$tool" "${args[@]}"
date -u
