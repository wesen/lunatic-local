#!/bin/bash
# From Spark parent, preserve an unmodified release build for the public HTTP test.
set -euo pipefail
date -u
cd "$1"
test -f .probe-root
sha256sum crates/cuda/src/{runner,qwen4_dflash2}.rs crates/cuda/tests/mtp_spec.rs crates/serve/src/lib.rs
cargo=/home/manuel/.cargo/bin/cargo
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
"$cargo" build -p lunatic-local --locked --no-default-features --features cuda --bin lunatic-local --bin perf_inkling
"$cargo" test -p cuda --locked --features cuda --test mtp_spec --no-run
sha256sum target/debug/{lunatic-local,perf_inkling}
date -u
