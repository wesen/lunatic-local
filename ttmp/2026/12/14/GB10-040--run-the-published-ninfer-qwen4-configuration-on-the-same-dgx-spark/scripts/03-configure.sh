#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
test -f slim/.probe-root
src=$here/.external/ninfer
p=$here/.external/deps/usr
lib=$p/lib/aarch64-linux-gnu
export PKG_CONFIG_PATH="$lib/pkgconfig"
export LD_LIBRARY_PATH="$lib:/usr/local/cuda/lib64"
cd "$src"
date -u
test "$(git rev-parse HEAD)" = c64a4600f9603ab41c2455845907d754b33c495b
git diff --exit-code --stat
git diff --cached --exit-code --stat
cmake --list-presets | grep dgx-spark-release
cmake --preset dgx-spark-release \
  -DCMAKE_CUDA_COMPILER=/usr/local/cuda/bin/nvcc \
  -DCUDAToolkit_ROOT=/usr/local/cuda \
  -DCMAKE_PREFIX_PATH="$p" \
  -DCMAKE_LIBRARY_PATH="$lib" \
  -DCMAKE_INCLUDE_PATH="$p/include;$p/include/aarch64-linux-gnu"
ninja -C build/dgx-spark-release -n ninfer-serve | tail -4
date -u
