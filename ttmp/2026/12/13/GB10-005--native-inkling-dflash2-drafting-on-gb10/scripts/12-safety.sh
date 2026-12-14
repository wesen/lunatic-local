#!/bin/bash
# Exercise tap packing, context commit, attention and selector through real GPU graphs.
set -euo pipefail
date -u
bin=$1/target/debug/perf_inkling
model=/home/manuel/data/inkling/models/Inkling-2-Mini
san=/usr/local/cuda/bin/compute-sanitizer
"$san" --version
sha256sum "$bin"
for tool in memcheck synccheck; do
    echo "tool=$tool substring=df2"
    INK_NO_WARMUP=1 INK_LOG_SPEC=1 "$san" --tool "$tool" --error-exitcode 1 --kernel-name kns=df2 \
        "$bin" --tp 1 --ctx 32768 --model "$model" --draft "$PWD/df2" --iters 16
done
date -u
