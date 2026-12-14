#!/bin/bash
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
cd "$1"; test -f .probe-root
sha256sum crates/cuda/cu/{qwen4_dflash2.cu,qwen4_common.cuh,common.cuh,params.h}
nv=/usr/local/cuda/bin/nvcc
"$nv" --version
"$nv" -arch=sm_121a -std=c++17 -O3 -Icrates/cuda/cu -diag-suppress 177 "$here/00-launch.cu" -o "$here/probe"
"$here/probe"
date -u
