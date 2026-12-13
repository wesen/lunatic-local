#!/bin/bash
set -eu
nv=/usr/local/cuda/bin/nvcc
"$nv" 02-probe.cu -lcuda -o probe
./probe
mkdir -p sm_121a sm_121 sm_120a
for arch in sm_121 sm_120a sm_121a; do
    "$nv" -arch=$arch -O3 -std=c++17 -diag-suppress 177 -cubin cu/inkling2_moe_sm120.cu -o $arch/moe.cubin || continue
    ./probe $arch/moe.cubin
done
printf '%s\n' cu/*.cu | xargs -P4 -n1 bash -c '/usr/local/cuda/bin/nvcc -arch=sm_121a -O3 -std=c++17 -diag-suppress 177 -cubin "$1" -o "sm_121a/$(basename "$1").cubin"' _ || echo "failed modules"
./probe sm_121a/*.cu.cubin
