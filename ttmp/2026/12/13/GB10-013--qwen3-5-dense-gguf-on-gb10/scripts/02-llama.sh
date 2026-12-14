#!/bin/bash
# Compare the same quantization on the Spark. Keep each benchmark family separate.
set -euo pipefail
date -u
bin=/home/manuel/code/wesen/2026-11-21--inkling-small/vendor/llama.cpp/build/bin
model=weights/dense/Qwen3.5-4B-Q4_K_M.gguf
sha256sum "$bin/llama-bench" "$model"
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
"$bin/llama-bench" --offline -m "$model" -fa on -p 512,4096 -n 128 -o json
date -u
