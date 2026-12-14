#!/bin/bash
# Run the same full greedy comparison, changing either KV representation or dense projection precision.
set -euo pipefail
bin=$1/target/release/perf_qwen4_cuda
sha256sum "$bin"
date -u
for opt in --kv-bf16 --bf16 both default; do
    echo "TEST $opt"
    flags=("$opt")
    if [[ "$opt" == both ]]; then flags=(--bf16 --kv-bf16); fi
    if [[ "$opt" == default ]]; then flags=(); fi
    ret=0
    "$bin" --model weights/q4 --draft weights/draft --ctx 32768 --chunk 2048 --verify-parity "${flags[@]}" || ret=$?
    echo "STATUS $opt $ret"
    date -u
done
