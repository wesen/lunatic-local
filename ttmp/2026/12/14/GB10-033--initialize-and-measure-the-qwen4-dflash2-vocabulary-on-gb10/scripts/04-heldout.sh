#!/bin/bash
# A fresh process per trial, same second schedule seed and one warmup, no operator-cache reset.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
test "$(cat gb33-release.rc)" = 0
suite=$1
case "$suite" in
    short) args=(--iters 1024);;
    long) args=(--iters 16384 --only long_decode_aime26_15,long_decode_aime26_30);;
    *) exit 1;;
esac
date -u
sha256sum "$d"/probe-{fill,adapt} "$d"/messages/cases.tsv weights/q4/config.json weights/draft/config.json
for trial in a1 b1 b2 a2; do
    mode=fill
    if [[ "$trial" = b* ]]; then mode=adapt; fi
    echo "TRIAL $suite $trial $mode"
    nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
    date -u
    "$d/probe-$mode" --model weights/q4 --draft weights/draft --ctx 131072 --chunk 4096 \
        --verify-parity --cases "$d/messages" --seed-index 1 "${args[@]}"
    echo "ENDTRIAL"
    date -u
done
