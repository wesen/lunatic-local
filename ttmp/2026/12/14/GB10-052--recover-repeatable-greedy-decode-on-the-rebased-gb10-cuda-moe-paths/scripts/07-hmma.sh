#!/bin/bash
# Same perf_flint binary, restored dense math only, two orders.
set -euo pipefail
p=order52/target/release/perf_flint
test "$(cat gb52-precision.rc)" = 0
date -u
sha256sum "$0" "$p"
args=(--model weights/flint/Flint-v1.1-NVFP4.gguf --ctx 8192 --tp 1 --chunk 2048)
echo ARGS "$p" "${args[@]}"
for pair in forward reverse; do
    echo ORDER "$pair"
    modes=(stock hmma)
    if test "$pair" = reverse;then modes=(hmma stock);fi
    for mode in "${modes[@]}"; do
        export LUNATIC_NVFP4_HMMA=0
        if test "$mode" = hmma;then export LUNATIC_NVFP4_HMMA=1;fi
        echo PRECISION "$mode"
        "$p" "${args[@]}" --prefill-parity --prompt-len 512
        "$p" "${args[@]}" --prompt-len 4096 --iters 128
    done
done
date -u
