#!/bin/bash
set -eu
here=$(realpath "$(dirname "$0")")
cd probe
test -f .probe-root
date -u
cp "$here/11-state.rs" crates/cuda/tests/gb10_state.rs
sha256sum crates/cuda/src/runner.rs crates/cuda/tests/gb10_state.rs
CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 /home/manuel/.cargo/bin/cargo test --locked \
    -p cuda --features cuda --test gb10_state -- --test-threads=1 --nocapture
date -u
