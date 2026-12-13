#!/bin/bash
set -eu
# No routing instrumentation or tile experiments in this clone.
git clone --quiet --local repo validation
cd validation
git apply ../00-sm121a.patch
export CUDA_ARCHS=sm_120a,sm_86,sm_121a CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
~/.cargo/bin/cargo test --locked -p cuda --features cuda --test kernels_smoke \
  --test runner_parity --test mtp_spec --no-fail-fast -- --test-threads=1
