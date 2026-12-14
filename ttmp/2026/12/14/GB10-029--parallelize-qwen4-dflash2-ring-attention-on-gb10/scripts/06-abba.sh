#!/bin/bash
# One timed public JSONL response per fresh server after the same warmup.
set -euo pipefail
api=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh
client=repo/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/03-run.py
here=$(realpath "$(dirname "$0")")
date -u
for trial in a1 b1 b2 a2; do
    bin=$1
    if [[ "$trial" == b* ]]; then bin=$2; fi
    echo "TRIAL $trial $bin"
    head -1 /proc/stat
    bash "$api" "$bin/target/release" q4 df2 16384 1 --client "$client" saturation penalty
    head -1 /proc/stat
done
date -u
