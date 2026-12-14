#!/bin/bash
# Match the toolkit named by the pinned project's README. Extract, never install.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
dest=$here/.external/cuda134
mkdir -p "$dest/pkgs"
cd "$dest/pkgs"
date -u
names=(cuda-profiler-api cuda-nvcc cuda-nvtx cuda-cudart-dev cuda-cudart cccl cuda-culibos-dev cuda-driver-dev libnvvm cuda-crt libnvptxcompiler)
for pkg in "${names[@]}";do
    name=$pkg-13-4
    spec=13.4.92-1
    if test "$pkg" = cccl;then spec=13.3.4.3.1-1;fi
    path=$(apt-cache show "$name=$spec"|awk '/^Filename:/{print $2;exit}')
    sum=$(apt-cache show "$name=$spec"|awk '/^SHA256:/{print $2;exit}')
    file=$(basename "$path")
    echo "$name=$spec $file"
    test -f "$file" || apt-get download "$name=$spec"
    echo "$sum  $file"|sha256sum -c
    sha256sum "$file"
    dpkg-deb -x "$file" ..
done
root=$dest/usr/local/cuda-13.4
"$root/bin/nvcc" --version
"$root/bin/ptxas" --version
cat >"$dest/probe.cu" <<'CU'
#include <cuda_runtime.h>
#include <cuda_profiler_api.h>
#include <nvtx3/nvToolsExt.h>
__global__ void convert(unsigned* y, unsigned a, unsigned short b) {
    unsigned x, s;
    asm("{.reg .b8 c; cvt.u8.u32 c,%1; cvt.rn.bf16x2.e2m1x2 %0,c;}" : "=r"(x) : "r"(a));
    asm("cvt.rn.bf16x2.e4m3x2 %0, %1;" : "=r"(s) : "h"(b));
    y[0]=x; y[1]=s;
}
int main(){return 0;}
CU
for cuda in /usr/local/cuda "$root";do
    echo "probe $cuda"
    if "$cuda/bin/nvcc" -std=c++20 '--generate-code=arch=compute_121a,code=[compute_121a,sm_121a]' "$dest/probe.cu" -o "$dest/probe";then
        "$dest/probe"
        echo "PROBE_OK $cuda"
    else
        echo "PROBE_FAILED $cuda"
        test "$cuda" = /usr/local/cuda
    fi
done
date -u
