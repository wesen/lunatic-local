#!/bin/bash
set -eu
# Share the allocator, deterministic data generator and timer with the sweep.
sed '/^#include "cu\//d; /^#include "variants/d; /^int main/,$d' 06-bench.cu > helpers.cuh
/usr/local/cuda/bin/nvcc -gencode arch=compute_121a,code=sm_121a -O3 -std=c++17 -diag-suppress 177 16-pair.cu -o pair
./pair
