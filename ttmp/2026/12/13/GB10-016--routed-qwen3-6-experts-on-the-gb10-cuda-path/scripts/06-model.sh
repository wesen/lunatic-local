#!/bin/bash
# First use creates the lossless sidecar next to the unchanged public GGUF.
set -euo pipefail
date -u
bin=$1/target/$2
model=weights/moe/Qwen3.6-35B-A3B-UD-IQ4_XS.gguf
sha256sum "$bin"/{perf_qwen35,lunatic-local} "$model"
"$bin/lunatic-local" --version
"$bin/lunatic-local" info "$model" --ctx 8192 --slots 1 --tp 1
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
args=(--model "$model" --ctx 8192 --chunk 1024 --tp 1 --no-draft)
"$bin/perf_qwen35" "${args[@]}" --iters 16
date -u
"$bin/perf_qwen35" "${args[@]}" --prefix-test --iters 16
date -u
"$bin/perf_qwen35" "${args[@]}" --niah --prompt-len 4096 --iters 32
date -u
stat -c '%s %n' weights/moe/*.qsc
