#!/bin/bash
# Standalone server only. Keep the installed CUDA toolkit and the scratch headers.
set -euo pipefail
test -f slim/.probe-root
here=$(realpath "$(dirname "$0")")
p=$here/.external/deps/usr
lib=$p/lib/aarch64-linux-gnu
export PKG_CONFIG_PATH="$lib/pkgconfig"
# Ubuntu installs the generated hwloc header below the target-specific include directory.
export CPLUS_INCLUDE_PATH="$p/include/aarch64-linux-gnu"
printf '#include <hwloc.h>\nstatic_assert(HWLOC_API_VERSION >= 0x20000);\n' | c++ -std=gnu++20 -I "$p/include" -x c++ -fsyntax-only -
echo HEADER_OK
export LD_LIBRARY_PATH="$lib:/usr/local/cuda/lib64"
cd "$here/.external/ninfer"
date -u
test "$(git rev-parse HEAD)" = c64a4600f9603ab41c2455845907d754b33c495b
git diff --exit-code --stat
git diff --cached --exit-code --stat
# Limit the number of simultaneous compiler processes. The Spark uses shared DRAM.
cpus=$(getconf _NPROCESSORS_ONLN)
jobs=$(( (cpus+1)/2 ))
echo "processors $cpus jobs $jobs"
free -b
root=$here/.external/cuda134/usr/local/cuda-13.4
export LD_LIBRARY_PATH="$lib:$root/lib64"
test -x "$root/bin/nvcc"
build=build/dgx-spark-134
cmake --preset dgx-spark-release -B "$build" \
  -DCMAKE_CUDA_COMPILER="$root/bin/nvcc" \
  -DCUDAToolkit_ROOT="$root" \
  -DCMAKE_PREFIX_PATH="$p" \
  -DCMAKE_LIBRARY_PATH="$lib" \
  -DCMAKE_INCLUDE_PATH="$p/include;$p/include/aarch64-linux-gnu"
grep -F 'CMAKE_CUDA_COMPILER:' "$build/CMakeCache.txt" |grep -F "$root/bin/nvcc"
ninja -C "$build" -n ninfer-serve |tail -4
time cmake --build "$build" --parallel "$jobs" --target ninfer-serve
date -u
bin=$build/apps/ninfer-serve
sha256sum "$bin"
ldd "$bin" | grep -E 'not found|hwloc|uring|jpeg|cuda|avformat|libcurl' || true
"$bin" --help
date -u
