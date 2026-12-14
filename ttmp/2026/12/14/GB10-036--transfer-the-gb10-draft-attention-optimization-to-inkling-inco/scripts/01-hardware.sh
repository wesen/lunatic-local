#!/bin/bash
# Run the production and geometry comparison, then hardware correctness checks for both branches.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
tree=$1
test -f "$tree/.probe-root"
date -u
sha256sum "$here/.generated/01-bench.cu" "$tree"/crates/cuda/{cu/qwen4_dflash2.cu,src/qwen4_dflash2.rs,tests/qwen4_kernels.rs}
nv=/usr/local/cuda/bin/nvcc
"$nv" --version
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
"$nv" -arch=sm_121a -std=c++17 -O3 -I"$tree/crates/cuda/cu" -diag-suppress 177 "$here/.generated/01-bench.cu" -o "$here/bench"
"$here/bench"
date -u
bash "$tree/ttmp/2026/12/14/GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10/scripts/04-test.sh" "$tree"
