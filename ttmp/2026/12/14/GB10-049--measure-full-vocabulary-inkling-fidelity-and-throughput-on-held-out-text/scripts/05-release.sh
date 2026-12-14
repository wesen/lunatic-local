#!/bin/bash
set -euo pipefail
test "$(cat gb49-build.rc)" = 0
here=$(realpath "$(dirname "$0")")
tree=$(realpath "$1")
stage=$here/.external/clock
mkdir -p "$stage"
test -f "$tree/.probe-root"
cp "$here/.external/00-ids.rs" "$stage"
cp "$here/05-clock.rs" "$stage/01-forced.rs"
sed -e '/^export CARGO_PROFILE_DEV/d' -e 's/cargo build --locked/cargo build --release --locked/' -e 's,target/debug/,target/release/,' \
    "$here/.external/01-build.sh" >"$stage/01-build.sh"
grep -F 'cargo build --release' "$stage/01-build.sh"
sha256sum "$stage/"* "$tree"/crates/cuda/cu/inkling2_{attn.cu,norm_res.cu,common.cuh}
time bash "$stage/01-build.sh" "$tree"
cp "$tree/target/release/perf_inkling" "$stage/perf_inkling"
date -u
