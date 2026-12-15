#!/bin/bash
# Build once. A and B use the same two slots, context and precision-independent controls.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
date -u
sha256sum "$0" "$d"/.external/probe-{base,both} weights/q4/config.json weights/draft/config.json
run(){
    local name=$1 slots=$2 arm=$3 variant=$4
    shift 4
    local narrow=0
    if test "$arm" = both;then narrow=1;fi
    echo START "$name" "$slots" "$arm" "$variant"
    date -u
    LUNATIC_SLOTS=$slots Q4_NO_W16=$narrow "$d/.external/probe-$arm" --model weights/q4 --draft weights/draft \
        --ctx 8192 --chunk 2048 --verify-parity --iters 128 "$@"
    echo FINISH "$name" "$slots" "$arm" "$variant"
    date -u
}
run ref 1 base greedy --no-draft
run ref 1 base sampled --no-draft --verify-sampled
for side in forward swapped;do
    flags=()
    order=(base both)
    if test "$side" = swapped;then
        order=(both base)
        flags=(--invert)
    fi
    for policy in "${order[@]}";do
        run "$side" 2 "$policy" greedy --no-draft "${flags[@]}"
        run "$side" 2 "$policy" draft "${flags[@]}"
        run "$side" 2 "$policy" sampled --no-draft --verify-sampled "${flags[@]}"
    done
done
date -u
