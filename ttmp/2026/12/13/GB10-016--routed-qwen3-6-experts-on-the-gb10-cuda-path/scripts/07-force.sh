#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
date -u
path=crates/cuda/tests/gb16_force.rs
test ! -e "$path"
python3 "$here/07-force.py" > "$path"
trap 'mv "$path" "$here/force.rs"' EXIT
sha256sum "$path"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 LUNATIC_REQUIRE_GPU=1
/home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --test gb16_force qwen35_routed -- --nocapture --test-threads=1
date -u
