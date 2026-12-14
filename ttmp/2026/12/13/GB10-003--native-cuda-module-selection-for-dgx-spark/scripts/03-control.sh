#!/bin/bash
# Reproduce GB10-001/04-run.sh baseline using a release built without CUDA_ARCHS.
set -euo pipefail
cd repo
date -u
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
model=/home/manuel/data/inkling/models/Inkling-2-Mini
bench=(target/release/perf_inkling --model "$model" --ctx 32768 --tp 1)
sha256sum "${bench[0]}" "$model/config.json" "$model/tokenizer.json"
export INK_LOG_SPEC=1
"${bench[@]}" --no-draft --iters 128
"${bench[@]}" --iters 128
"${bench[@]}" --pp 512
"${bench[@]}" --verify-parity
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
date -u
