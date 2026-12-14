#!/bin/bash
# From the Spark workspace parent, pass the dev tree name. Inspect source layout before testing.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
date -u
cargo=/home/manuel/.cargo/bin/cargo
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 LUNATIC_REQUIRE_GPU=1
sha256sum crates/cuda/src/qwen35.rs crates/cuda/tests/tp2_qwen35_parity.rs "$here/00-inspect.rs"
tmp=crates/cuda/tests/gb14_inspect.rs
test ! -e "$tmp"
cp "$here/00-inspect.rs" "$tmp"
trap 'mv "$tmp" "$here/inspected.rs"' EXIT
"$cargo" test --locked -p cuda --features cuda --test gb14_inspect -- --nocapture
"$cargo" test --locked -p cuda --features cuda --test tp2_qwen35_parity -- --nocapture --test-threads=1
date -u
