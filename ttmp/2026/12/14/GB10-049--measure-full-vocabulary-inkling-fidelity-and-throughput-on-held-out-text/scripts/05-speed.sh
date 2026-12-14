#!/bin/bash
# Measure steady state, independent of the eager probability export. Each order occurs once.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
clock=$here/.external/clock/perf_inkling
model=/home/manuel/data/inkling/models/Inkling-2-Mini
for tag in gb49-release gb49-summary;do test "$(cat "$tag.rc")" = 0;done
best=$1
# The preregistered comparison removes a single conversion (14).
# Mask 12 is a separate exploratory run after observing all full scores.
case "$best" in 14|13|11|7|12) ;; *) echo "Unexpected mask";exit 1;;esac
date -u
sha256sum "$0" "$here/00-ids.json" "$clock" "$model/config.json"
export INK_NO_PREFIX_CACHE=1
arm(){
    echo TRIAL "$block" "$1"
    date -u
    nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
    "$clock" --model "$model" --ctx 32768 --tp 1 --verify-parity --no-draft --factors "$1"
}
block=0
for order in "15 $best 0" "$best 0 15" "0 15 $best" "0 $best 15" "15 0 $best" "$best 15 0";do
    block=$((block+1))
    for q in $order;do arm "$q";done
done
date -u
