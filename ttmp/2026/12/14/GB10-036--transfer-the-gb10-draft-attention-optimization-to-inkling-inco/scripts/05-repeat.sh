#!/bin/bash
# Four fresh four-launch blocks. Balance order within each block and which kernel starts it.
set -euo pipefail
test "$(cat gb36-paired.rc)" = 0
# Keep both the original and refreshed release measurements free from concurrent linking.
for job in gb36-refresh gb49-reference gb49-native gb49-scores gb49-serve gb49-summary gb49-release;do
    while tmux has-session -t "=$job" 2>/dev/null; do sleep 1;done
done
d=$(realpath "$(dirname "$0")")
model=/home/manuel/data/inkling/models/Inkling-2-Mini
sha256sum "$d"/{serial,pair}/perf_inkling "$model"/config.json df2/config.json
export INK_LOG_SPEC=1
date -u
for block in ABBA BAAB BAAB ABBA;do
    echo BLOCK "$block"
    for ((i=0;i<4;i++));do
        arm=serial
        if test "${block:i:1}" = B;then arm=pair;fi
        echo DIRECT "$arm"
        nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw,memory.used --format=csv
        "$d/$arm/perf_inkling" --model "$model" --ctx 32768 --tp 1 --draft "$PWD/df2" --iters 128
        date -u
    done
done
