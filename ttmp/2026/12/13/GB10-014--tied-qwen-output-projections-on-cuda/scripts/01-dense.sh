#!/bin/bash
# Test the CUDA embedding choice, then reuse the same model and sidecar from GB10-013.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
test -f "$1/.probe-root"
date -u
bash "$here/00-probe.sh" "$1"
(
    cd "$1"
    export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
    /home/manuel/.cargo/bin/cargo build --locked --no-default-features --features cuda --bin perf_qwen35 --bin lunatic-local
    sha256sum target/debug/{perf_qwen35,lunatic-local}
)
bin=$1/target/debug
model=weights/dense/Qwen3.5-4B-Q4_K_M.gguf
"$bin/lunatic-local" info "$model" --ctx 8192 --slots 1
args=(--model "$model" --ctx 8192 --tp 1 --no-draft)
"$bin/perf_qwen35" "${args[@]}" --iters 32
"$bin/perf_qwen35" "${args[@]}" --prefix-test --prompt-len 1024
"$bin/perf_qwen35" "${args[@]}" --niah --prompt-len 4096
date -u
