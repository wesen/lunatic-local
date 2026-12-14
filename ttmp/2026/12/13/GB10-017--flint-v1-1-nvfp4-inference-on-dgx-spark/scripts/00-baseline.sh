#!/bin/bash
# Stock Flint CUDA path with standard pp512, tg128 and a second prefill chunk.
set -euo pipefail
test -f "$1/.probe-root"
date -u
model=weights/flint/Flint-v1.1-NVFP4.gguf
bin=$1/target/release
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
sha256sum "$bin"/{lunatic-local,perf_flint} "$model"
"$bin/lunatic-local" info "$model" --ctx 8192 --slots 1
args=(--model "$model" --ctx 8192 --tp 1)
run_case() {
    echo CASE "$@"
    date -u
    if "$bin/perf_flint" "${args[@]}" "$@"; then
        echo OK "$@"
    else
        echo FAIL "$@"
    fi
}
run_case --iters 32
ls -l weights/flint
run_case --prefill-parity --prompt-len 512
run_case --prefix-test --prompt-len 1024
run_case --niah --prompt-len 4096
for n in 512 4096 4096 512; do
    run_case --prompt-len "$n" --iters 128
done
date -u
