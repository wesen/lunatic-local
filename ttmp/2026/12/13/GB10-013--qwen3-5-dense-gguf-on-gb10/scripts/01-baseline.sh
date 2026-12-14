#!/bin/bash
# Stock dense CUDA path with standard pp512, tg128 and a second prefill chunk.
set -euo pipefail
test -f "$1/.probe-root"
date -u
model=weights/dense/Qwen3.5-4B-Q4_K_M.gguf
bin=$1/target/release
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
sha256sum "$bin"/{lunatic-local,perf_qwen35} "$model"
"$bin/lunatic-local" info "$model" --ctx 8192 --slots 1
args=(--model "$model" --ctx 8192 --tp 1 --no-draft)
run_case() {
    echo CASE "$@"
    date -u
    if "$bin/perf_qwen35" "${args[@]}" "$@"; then
        echo OK "$@"
    else
        echo FAIL "$@"
    fi
}
run_case --iters 32
ls -l weights/dense
run_case --prefix-test --prompt-len 1024
run_case --niah --prompt-len 4096
for n in 512 4096 4096 512; do
    run_case --prompt-len "$n" --iters 128
done
date -u
