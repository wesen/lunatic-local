#!/bin/bash
# Exercise the new CUDA suite serially on the real device, including TP simulation.
set -euo pipefail
tree=$1
date -u
cd "$tree"
cat .probe-root
nvidia-smi --query-gpu=name,driver_version,compute_cap --format=csv
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
time /home/manuel/.cargo/bin/cargo test --locked --no-default-features --features cuda -p cuda -p serve --no-fail-fast -- --test-threads=1 --nocapture
date -u
