#!/bin/bash
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
cd "$1"; test -f .probe-root
sha256sum crates/cuda/cu/qwen4_dflash2.cu "$here"/01-*.{cu,cuh} "$here/02-vector.cuh"
sed '/#include "01-split.cuh"/a #include "02-vector.cuh"
    /TEST(32,4)/,/#undef TEST/c\
        TEST(16,16);\
#define VEC(G,Q) check("v" #G "x" #Q,[&]{vec_attention<G,Q><<<dim3(nh/Q,count),G*16>>>(args);},vec_attention<G,Q>)\
        VEC(8,1);VEC(16,1);VEC(24,1);VEC(32,1);\
        VEC(8,2);VEC(16,2);VEC(24,2);VEC(32,2);\
        VEC(8,4);VEC(16,4);\
#undef VEC' "$here/01-bench.cu" >"$here/02-bench.cu"
sha256sum "$here/02-bench.cu"
nv=/usr/local/cuda/bin/nvcc
"$nv" -arch=sm_121a -std=c++17 -O3 -Icrates/cuda/cu -diag-suppress 177 "$here/02-bench.cu" -o "$here/bench2"
"$here/bench2"
date -u
