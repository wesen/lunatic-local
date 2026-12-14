#!/bin/bash
# Direct CUDA parity before speed tests. All checkpoint files have pinned digests in GB10-011.
set -euo pipefail
test -f "$1/.probe-root"
date -u
model=$PWD/weights/q4
draft=$PWD/weights/draft
bin=$1/target/release
sha256sum "$bin"/{lunatic-local,perf_qwen4_cuda} "$model"/{config.json,model.safetensors.index.json} "$draft/config.json"
for item in "$model" "$draft"; do du -sb "$item"; done
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
"$bin/lunatic-local" --version
# The estimator is GGUF only. Document the actual behavior on native safetensors.
"$bin/lunatic-local" info "$model" --ctx 32768 --slots 1 || echo 'native info unavailable'
args=(--model "$model" --ctx 32768 --chunk 2048)
echo PARITY
"$bin/perf_qwen4_cuda" "${args[@]}" --draft "$draft" --verify-parity
date -u
for mode in plain df2 df2 plain; do
    flags=(--no-draft)
    if [[ "$mode" == df2 ]]; then flags=(--draft "$draft"); fi
    echo "MODE $mode"
    "$bin/perf_qwen4_cuda" "${args[@]}" "${flags[@]}" --iters 128
    date -u
done
for n in 512 4096; do
    "$bin/perf_qwen4_cuda" "${args[@]}" --no-draft --pp "$n"
    date -u
done
