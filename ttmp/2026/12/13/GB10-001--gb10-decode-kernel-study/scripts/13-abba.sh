#!/bin/bash
set -eu
# Run from scratch, after 00-build.sh. Existing opt-in fused modes are off.
python3 12-split.py
cd repo
CUDA_ARCHS=sm_121a CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 \
  ~/.cargo/bin/cargo build --locked --no-default-features --features cuda --bin perf_inkling
cd ..
b=(repo/target/debug/perf_inkling --model /home/manuel/data/inkling/models/Inkling-2-Mini --ctx 32768 --tp 1)
for split in 0 1 1 0; do
  echo "GB10_SPLIT=$split"
  GB10_SPLIT=$split "${b[@]}" --no-draft --iters 128
done
GB10_SPLIT=1 "${b[@]}" --verify-parity
