#!/bin/bash
# Run on the uninstrumented clone after 00-build.sh, before 12-split.py.
set -eu
cd repo
CUDA_ARCHS=sm_121a ~/.cargo/bin/cargo build --locked --release --no-default-features --features cuda --bin perf_inkling --bin lunatic-local
cd ..
bash 23-release-run.sh
