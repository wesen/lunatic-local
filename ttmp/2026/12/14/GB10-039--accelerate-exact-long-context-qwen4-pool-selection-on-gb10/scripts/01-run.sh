#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
tree=$1
test -f "$tree/.probe-root"
date -u
sha256sum "$d"/01-*cu* "$tree"/crates/cuda/cu/{qwen4_qsa.cu,qwen4_common.cuh,common.cuh}
nv=/usr/local/cuda/bin/nvcc
"$nv" --version
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
"$nv" -arch=sm_121a -std=c++17 -O3 -I"$tree/crates/cuda/cu" -diag-suppress 177 "$d/01-bench.cu" -o "$d/bench"
"$d/bench"
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
date -u
for tool in memcheck racecheck synccheck; do
    /usr/local/cuda/bin/compute-sanitizer --tool "$tool" --error-exitcode 2 "$d/bench" brief
done
date -u
