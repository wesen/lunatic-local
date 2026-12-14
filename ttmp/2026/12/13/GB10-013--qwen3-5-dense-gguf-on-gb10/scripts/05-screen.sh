#!/bin/bash
# Measure one variable on an identical release CLI. Two complete order reversals.
set -euo pipefail
date -u
bin=$1/target/release/perf_qwen35
model=weights/dense/Qwen3.5-4B-Q4_K_M.gguf
sha256sum "$bin" "$model"
for mode in screened full full screened; do
    date -u
    echo "MODE $mode"
    option=0
    if [[ "$mode" == full ]]; then option=1; fi
    LUNATIC_NO_Q6KP=$option "$bin" --model "$model" --ctx 8192 --tp 1 --no-draft --prompt-len 512 --iters 128
done
date -u
