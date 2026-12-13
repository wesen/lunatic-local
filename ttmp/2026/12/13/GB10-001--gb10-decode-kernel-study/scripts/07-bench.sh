#!/bin/bash
set -eu
python3 05-variants.py
/usr/local/cuda/bin/nvcc -gencode arch=compute_121a,code=sm_121a -O3 -std=c++17 -diag-suppress 177 06-bench.cu -o bench
./bench
