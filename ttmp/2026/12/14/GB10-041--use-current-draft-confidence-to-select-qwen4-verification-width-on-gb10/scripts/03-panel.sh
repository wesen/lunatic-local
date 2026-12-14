#!/bin/bash
# Fresh processes preserve order within the short and long held-out schedules.
set -euo pipefail
tree=$1
d=$(realpath "$tree/$2/scripts")
s="$d/.external/paired"
suite=$3
case "$suite" in
    cross) args=(--iters 128 --only long_decode_aime26_01,scenario_code_python,scenario_story_zh_dialogue,scenario_structured_jsonl); order=(ordinary a1 b1);;
    short) args=(--iters 1024); order=(a1 b1 b2 a2);;
    long) args=(--iters 16384 --only long_decode_aime26_15,long_decode_aime26_30); order=(a1 b1 b2 a2);;
    *) exit 1;;
esac
date -u
sha256sum "$s"/probe-{base,trial} "$s"/messages/cases.tsv weights/q4/config.json weights/draft/config.json
for arm in "${order[@]}"; do
    mode=base
    extra=()
    if [[ "$arm" = b* ]]; then mode=trial; fi
    if [[ "$arm" = ordinary ]]; then extra=(--no-draft); fi
    echo "TRIAL $suite $arm $mode"
    nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
    date -u
    INK_LOG_SPEC=1 "$s/probe-$mode" --model weights/q4 --draft weights/draft --ctx 131072 --chunk 4096 \
        --verify-parity --cases "$s/messages" --seed-index 1 "${args[@]}" "${extra[@]}"
    echo "ENDTRIAL"
    date -u
done
