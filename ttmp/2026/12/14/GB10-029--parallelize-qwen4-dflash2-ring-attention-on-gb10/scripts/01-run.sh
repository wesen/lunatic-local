#!/bin/bash
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
cd "$1"; test -f .probe-root
sha256sum crates/cuda/cu/qwen4_dflash2.cu "$here"/01-*.{cu,cuh}
nv=/usr/local/cuda/bin/nvcc
"$nv" -arch=sm_121a -std=c++17 -O3 -Icrates/cuda/cu -diag-suppress 177 "$here/01-bench.cu" -o "$here/bench"
"$here/bench"
date -u
