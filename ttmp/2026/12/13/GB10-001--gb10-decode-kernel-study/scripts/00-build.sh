#!/bin/bash
# From a scratch directory containing a clean 'repo' clone of 3b3fc97 and ticket scripts.
set -eu
cd repo
git apply ../00-sm121a.patch
CUDA_ARCHS=sm_121a CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 \
  ~/.cargo/bin/cargo build --locked --no-default-features --features cuda \
  --bin perf_inkling --bin lunatic-local
