#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
date -u
sha256sum "$d"/{04-stripes.py,03-native.py,01-bench.cu} {hc38,merge50}/crates/cuda/cu/qwen4_hc_ple.cu
python3 "$d/04-stripes.py" merge50 hc38 >"$d/.external/stripes.cu"
/usr/local/cuda/bin/nvcc -arch=sm_121a -std=c++17 -O3 -Ihc38/crates/cuda/cu -diag-suppress 177 \
    "$d/.external/stripes.cu" -o "$d/.external/stripes"
sha256sum "$d"/.external/stripes*
for i in 1 2;do
    echo TRIAL "$i"
    "$d/.external/stripes"
done
date -u
