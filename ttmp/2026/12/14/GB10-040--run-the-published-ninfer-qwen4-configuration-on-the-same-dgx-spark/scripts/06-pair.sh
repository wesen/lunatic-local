#!/bin/bash
# Labelled arms use unchanged clients and two fresh servers per implementation.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
api=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh
client=repo/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/03-run.py
tree=$1
prefix=$2
date -u
sha256sum "$0" "$d/05-run.sh" "$api" "$client"
for trial in a1 b1 b2 a2; do
    case "$trial" in a*) arm=ninfer;;b*) arm=$tree;;esac
    echo TRIAL "$trial" "$arm"
    head -1 /proc/stat
    if test "$arm" = ninfer;then
        bash "$d/05-run.sh" saturation "$prefix-$trial"
    else
        bash "$api" "$tree/target/release" q4 df2 16384 1 --client "$client" saturation penalty
    fi
    head -1 /proc/stat
done
date -u
