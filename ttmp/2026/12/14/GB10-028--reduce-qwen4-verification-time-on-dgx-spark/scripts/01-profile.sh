#!/bin/bash
# Profile an exploratory run. Headline rates come from separate unprofiled tests.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
label=$1
shift
bin=$here/probe-$label
d=$here/runs/$label
mkdir -p "$here/runs"
mkdir "$d"
date -u
nsys --version
sha256sum "$bin" "$here/request.txt" weights/q4/config.json weights/draft/config.json
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
nsys profile -t cuda --sample=none --cpuctxsw=none --cuda-graph-trace=node \
    -o "$d/trace" "$bin" --model weights/q4 --draft weights/draft --ctx 16384 --chunk 4096 \
        --verify-parity --example "$here/request.txt" --iters 2304 --penalty "$@" \
    2>&1 | tee "$d/profile.txt"
nsys stats --report cuda_gpu_kern_sum --format csv "$d/trace.nsys-rep" >"$d/summary.csv"
cd "$d"
sha256sum trace.nsys-rep trace.sqlite profile.txt summary.csv
du -h trace.*
python3 "$here/02-extract.py" "$d" "$here/$label.json.gz"
date -u
