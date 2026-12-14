#!/bin/bash
set -euo pipefail
nv=/usr/local/cuda/bin/nvcc
d=$(realpath "$(dirname "$0")")
mkdir -p "$d/.external"
printf '%s\n' '#if defined(__CUDA_ARCH__)' 'static_assert(__CUDA_ARCH__ == 1210);' '#endif' 'extern "C" __global__ void cap(int *x) {' '#ifdef __CUDA_ARCH__' '*x = __CUDA_ARCH__;' '#endif' '}' |
    "$nv" -arch=sm_121a -std=c++17 -x cu -ptx -o "$d/.external/arch.ptx" -
grep -E '\.target|1210' "$d/.external/arch.ptx"
