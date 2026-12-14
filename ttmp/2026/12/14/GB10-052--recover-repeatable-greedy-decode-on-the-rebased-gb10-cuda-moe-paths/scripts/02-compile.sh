#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
mkdir -p "$d/.external"
hdr=$(find merge50/target/release/build -name qsc_tables.cuh -print -quit)
test -f "$hdr"
date -u
sha256sum "$0" "$d/02-depend.cu" "$hdr"
for tree in merge50 order52; do
    cat "$tree"/.probe-root
    sha256sum "$tree"/crates/cuda/cu/{qsc_gemv.cu,qsc_common.cuh,common.cuh}
    time /usr/local/cuda/bin/nvcc -arch=sm_121a -std=c++17 -O3 -diag-suppress 177 \
        -I"$tree/crates/cuda/cu" -I"$(dirname "$hdr")" "$d/02-depend.cu" -o "$d/.external/test-$tree"
done
sha256sum "$d"/.external/test-*
cd order52
test "$(cat .probe-root)" = 0e1fd35ade61d0446b2851d993cd7cedf1ee51b6
time /home/manuel/.cargo/bin/cargo build --release --locked --no-default-features --features cuda -p lunatic-local --bin lunatic-local
date -u
