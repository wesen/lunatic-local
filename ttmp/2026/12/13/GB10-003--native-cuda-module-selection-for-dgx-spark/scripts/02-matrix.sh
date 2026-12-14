#!/bin/bash
# From the parent of repo. Use a separate cache for the three-image control.
set -eu
cd repo
date -u
sha256sum crates/cuda/tests/kernels_smoke.rs
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
cargo=/home/manuel/.cargo/bin/cargo
case "$1" in
native)
    time "$cargo" test --locked -p cuda --features cuda --test kernels_smoke \
        --test runner_parity --test mtp_spec --no-fail-fast -- --test-threads=1 --nocapture
    time "$cargo" test --locked -p lunatic-local --no-default-features --features cuda --bin perf_inkling -- --test-threads=1
    time "$cargo" build --locked --no-default-features --features cuda --bin perf_inkling --bin lunatic-local
    ;;
triple)
    CUDA_ARCHS=sm_120a,sm_86,sm_121a CARGO_TARGET_DIR=target/triple \
      "$cargo" test --locked -p cuda --features cuda --test kernels_smoke -- --test-threads=1 --nocapture
    find target/triple/debug/build -path '*/out/cubins.rs' -exec grep -H 'pub const BUILD_SM:\|pub const EXTRA_SM:\|^    ("sm_' {} \;
    ;;
esac
date -u
