#!/bin/bash
# Standalone server only. Keep the installed CUDA toolkit and the scratch headers.
set -euo pipefail
test -f slim/.probe-root
here=$(realpath "$(dirname "$0")")
p=$here/.external/deps/usr
lib=$p/lib/aarch64-linux-gnu
export PKG_CONFIG_PATH="$lib/pkgconfig"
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
build=build/dgx-spark-release
time cmake --build "$build" --parallel "$jobs" --target ninfer-serve
date -u
bin=$build/apps/ninfer-serve
sha256sum "$bin"
ldd "$bin" | grep -E 'not found|hwloc|uring|jpeg|cuda|avformat|libcurl' || true
"$bin" --help
date -u
