#!/bin/bash
# Same benchmark programs, context sizes and input lengths as GB10-013, 015, 016 and 017.
set -euo pipefail
test "$(cat gb50-release.rc)" = 0
date -u
sha256sum "$0"
for suite in "$@";do
    case "$suite" in
        dense) bin=perf_qwen35; args=(--model weights/dense/Qwen3.5-4B-Q4_K_M.gguf --ctx 8192 --tp 1 --no-draft);;
        moe) bin=perf_qwen35; args=(--model weights/moe/Qwen3.6-35B-A3B-UD-IQ4_XS.gguf --ctx 8192 --tp 1 --no-draft --chunk 1024);;
        flint|precision) bin=perf_flint; args=(--model weights/flint/Flint-v1.1-NVFP4.gguf --ctx 8192 --tp 1);;
        q4) bin=perf_qwen4_cuda; args=(--model "$PWD/weights/q4" --ctx 32768 --chunk 2048 --no-draft);;
        *) exit 1;;
    esac
    echo ARGS "$bin" "${args[@]}"
    if test "$suite" = precision;then
        for mode in stock disabled dense routed both;do
            (
                case "$mode" in
                    stock) ;;
                    disabled) export LUNATIC_NO_SM120_NVFP4=1;;
                    dense) export LUNATIC_NVFP4_DENSE_W4A4=1;;
                    routed) export LUNATIC_FORCE_SM120_NVFP4_MOE=1;;
                    both) export LUNATIC_NVFP4_DENSE_W4A4=1 LUNATIC_FORCE_SM120_NVFP4_MOE=1;;
                esac
                echo "PRECISION $mode"
                merge50/target/release/"$bin" "${args[@]}" --chunk 2048 --prefill-parity --prompt-len 512
                merge50/target/release/"$bin" "${args[@]}" --chunk 2048 --prompt-len 4096 --iters 128
            )
        done
        continue
    fi
    for n in 512 4096;do
        opts=(--prompt-len "$n" --iters 128)
        if test "$suite" = q4;then opts=(--pp "$n");fi
        for tree in old50 merge50 merge50 old50;do
            echo PROMPT "$suite" "$n" "$tree"
            date -u
            nvidia-smi --query-gpu=utilization.gpu,clocks.current.sm,power.draw --format=csv
            "$tree/target/release/$bin" "${args[@]}" "${opts[@]}"
        done
    done
done
date -u
