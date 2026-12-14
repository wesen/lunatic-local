#!/bin/bash
# Capture the five CLI verification requests with full CUDA graph node tracing.
# nsys files and a log sidecar stay next to this script inside an unused run directory.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
d="$here/runs/$2"
mkdir -p "$here/runs"
mkdir "$d"
bin=$1/perf_inkling
model=/home/manuel/data/inkling/models/Inkling-2-Mini
date -u
nsys --version
sha256sum "$bin" "$model/config.json" df2/config.json
INK_LOG_SPEC=1 nsys profile -t cuda --sample=none --cpuctxsw=none --cuda-graph-trace=node \
    -o "$d/trace" "$bin" --model "$model" --tp 1 --ctx 32768 --draft "$PWD/df2" --verify-parity \
    2>&1 | tee "$d/profile.txt"
nsys stats --report cuda_gpu_kern_sum --format csv "$d/trace.nsys-rep" >"$d/summary.csv"
cd "$d"
sha256sum trace.nsys-rep trace.sqlite profile.txt summary.csv
du -h trace.*
date -u
