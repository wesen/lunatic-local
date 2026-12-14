#!/bin/bash
# From the Spark parent, pass the development tree. Never leave instrumentation in place.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
date -u
src=crates/cuda/src/runner.rs
test ! -e "$src.gb18"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 LUNATIC_REQUIRE_GPU=1
cargo=/home/manuel/.cargo/bin/cargo
sha256sum "$src" "$here/01-ring.rs"
"$cargo" test -p cuda --locked --features cuda --test mtp_spec -- --test-threads=1
cp "$src" "$src.gb18"
trap 'mv "$src.gb18" "$src"; touch "$src"' EXIT
cat "$here/01-ring.rs" >> "$src"
sha256sum "$src"
"$cargo" test -p cuda --locked --features cuda --lib gb18_ring_replay -- --nocapture --test-threads=1
date -u
