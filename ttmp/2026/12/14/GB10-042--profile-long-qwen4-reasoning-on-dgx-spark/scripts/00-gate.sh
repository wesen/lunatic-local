#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
cd "$d"
date -u
nsys --version
/usr/local/cuda/bin/nvcc -std=c++17 -arch=sm_121a -O3 00-gate.cu -lcuda -o gate
nsys profile -t cuda --sample=none --cpuctxsw=none --cuda-graph-trace=node \
    --capture-range=cudaProfilerApi --capture-range-end=stop -o gate-trace ./gate
nsys stats --report cuda_gpu_kern_sum --format csv gate-trace.nsys-rep >gate.csv
cat gate.csv
grep -q 'inside_capture' gate.csv
if grep -E '(before|after)_capture' gate.csv; then exit 1; fi
date -u
