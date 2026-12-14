#!/bin/bash
# Paired release and diagnostic runs using the existing benchmark prompts.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
model=/home/manuel/data/inkling/models/Inkling-2-Mini
tool=$1/target/release/perf_inkling
test -f "$1/.probe-root"
date -u
sha256sum "$tool" "$here/trace" "$model/config.json" df2/config.json
nvidia-smi --query-gpu=name,utilization.gpu,clocks.current.sm,power.draw --format=csv
export INK_LOG_SPEC=1
args=(--model "$model" --ctx 32768 --tp 1)
for n in 512 4096 8192 8192 4096 512; do
    echo "PP $n"
    "$tool" "${args[@]}" --no-draft --pp "$n"
done
for mode in plain df2; do
    flags=(--no-draft)
    if [[ "$mode" = df2 ]]; then flags=(--draft "$PWD/df2"); fi
    for n in 8192 31744; do
        echo "CASE $mode $n"
        date -u
        if "$here/trace" "${args[@]}" "${flags[@]}" --niah "$n"; then
            echo "STATUS $mode $n ok"
        else
            echo "STATUS $mode $n failed"
        fi
    done
done
date -u
