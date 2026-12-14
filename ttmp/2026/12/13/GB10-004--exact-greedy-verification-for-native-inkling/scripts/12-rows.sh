#!/bin/bash
# Parent of the selected experimental worktree, with the GB10-004 production files overlaid.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
date -u
cp "$here/11-state.rs" crates/cuda/tests/gb10_state.rs
sha256sum crates/cuda/{src/runner.rs,cu/inkling2_attn.cu,tests/gb10_state.rs}
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
cargo=/home/manuel/.cargo/bin/cargo
"$cargo" test --locked -p cuda --features cuda --lib gb10_gqa3 -- --test-threads=1 --nocapture
"$cargo" test --locked -p cuda --features cuda --test gb10_state -- --test-threads=1 --nocapture
date -u
