#!/bin/bash
# Keep all GPU consumers serialized. Build the release binaries first.
set -eu
here=$(realpath "$(dirname "$0")")
model=/home/manuel/data/inkling/models/Inkling-2-Mini
for build in "$@"; do
    echo "EVAL $build"
    bin="$build/target/release/perf_inkling"
    sha256sum "$bin"
    bench=("$bin" --model "$model" --tp 1 --ctx 32768)
    date -u
    INK_LOG_SPEC=1 "${bench[@]}" --iters 128
    INK_LOG_SPEC=1 "${bench[@]}" --verify-parity
    date -u
done
