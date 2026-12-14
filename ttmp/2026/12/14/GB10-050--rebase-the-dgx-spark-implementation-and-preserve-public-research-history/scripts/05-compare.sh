#!/bin/bash
# Use the original HTTP client and server wrapper from GB10-011. One session per arm.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
wrap=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh
test "$(cat gb50-release.rc)" = 0
date -u
sha256sum "$0" "$wrap"
case "$1" in
  responses)
    for f in dense flint q4;do
        ctx=8192
        if test "$f" = q4;then ctx=32768;fi
        bash "$wrap" merge50/target/release "$f" plain "$ctx" 1 --client "$here/05-client.py" "$f"
    done
    ;;
  compare)
    shift
    for t in "$@";do
        case "$t" in
            dense|flint|moe) f=$t; mode=plain; ctx=8192;;
            q4|ink) f=$t; mode=plain; ctx=32768;;
            q4df|inkdf) f=${t%df}; mode=df2; ctx=32768;;
            *) exit 1;;
        esac
        r=0
        for tree in old50 merge50 merge50 old50;do
            r=$((r+1))
            echo "BENCH $t $r $tree"
            bash "$wrap" "$tree/target/release" "$f" "$mode" "$ctx" 1 single
            echo "ENDBENCH $t $r $tree"
        done
    done
    ;;
  prefetch)
    # No binary or prompt change. Force both options explicitly, with four balanced pairs.
    bin=merge50/target/release/perf_inkling
    args=(--model /home/manuel/data/inkling/models/Inkling-2-Mini --tp 1 --ctx 32768)
    sha256sum "$bin"
    for mode in plain draft;do
        if test "$mode" = plain;then flags=(--no-draft);else flags=(--draft df2);fi
        for force in 0 1 1 0 1 0 0 1;do
            echo "PREFETCH $mode $force"
            date -u
            nvidia-smi --query-gpu=utilization.gpu,clocks.current.sm,power.draw --format=csv
            INK_L2_PREFETCH=$force INK_NO_L2_PREFETCH=$((1-force)) "$bin" "${args[@]}" "${flags[@]}" --iters 128
        done
    done
    ;;
  *) exit 1;;
esac
date -u
