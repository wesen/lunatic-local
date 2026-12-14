#!/bin/bash
# Run from the parent of probe/ (clean production inputs, dev profile).
set -eu
cd probe
date -u
sha256sum crates/cuda/src/runner.rs crates/cli/src/bin/perf_inkling.rs
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
cargo=/home/manuel/.cargo/bin/cargo
"$cargo" test --locked -p cuda --features cuda --lib gb10_gqa3 -- --test-threads=1 --nocapture
"$cargo" test --locked -p cuda --features cuda --test mtp_spec --test runner_parity -- --test-threads=1
"$cargo" build --locked --no-default-features --features cuda --bin perf_inkling --bin lunatic-local
target/debug/perf_inkling --model /home/manuel/data/inkling/models/Inkling-2-Mini --ctx 32768 --tp 1 --verify-parity
date -u
