#!/bin/bash
# The no-draft path also generates the isolated ordinary reference. Keep the two greedy seeds implicit.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
date -u
bin="$here/probe-$1"
shift
sha256sum "$bin" weights/q4/config.json weights/draft/config.json
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
run() {
    local label=$1 slots=$2 iters=$3
    shift 3
    echo "MODE $label"
    LUNATIC_SLOTS="$slots" "$bin" --model weights/q4 --draft weights/draft --ctx 8192 --chunk 4096 \
        --verify-parity --iters "$iters" "$@"
    date -u
}
case "$1" in
    primary)
        run ordinary 1 128 --no-draft
        run batch 2 128 --no-draft
        run verify 2 128 ;;
    ablate)
        run batch 2 128 --no-draft --short
        Q4_NO_W16=1 run verify 2 128 --short --no-single ;;
    graph) Q4_NO_GRAPH=1 run eager 2 16 --no-draft --short ;;
    mixed) run mixed 2 64 --no-draft --long --short ;;
    reference)
        run ordinary 1 64 --no-draft --long
        run mixed 2 64 --no-draft --long --short ;;
    twin)
        run ordinary 1 128 --no-draft
        Q4_NO_W16=1 run narrow 2 128
        run verify 2 128 ;;
    sample)
        run sample1 1 128 --no-draft --verify-sampled
        run sample2 2 128 --no-draft --verify-sampled ;;
    sweep)
        run greedy 1 64 --no-draft
        run sweep 8 64 ;;
    wide)
        run greedy 1 32 --no-draft
        run wide 64 32 ;;
    *) exit 1 ;;
esac
