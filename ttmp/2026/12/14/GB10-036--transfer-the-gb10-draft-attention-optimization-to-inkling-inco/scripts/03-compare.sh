#!/bin/bash
# One physical GPU. ABBA for the short latency, both long-context cases, and the 40 prompts.
set -euo pipefail
tree=$(realpath "$1")
test -f "$tree/.probe-root"
here=$(realpath "$(dirname "$0")")
serve=repo/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/15-serve.sh
client=repo/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/01-types.py
args=(--model /home/manuel/data/inkling/models/Inkling-2-Mini --ctx 32768 --tp 1)
df2=(--draft "$PWD/df2")
sha256sum "$here"/{serial,pair}/{perf_inkling,lunatic-local} "$serve" "$client" "$PWD/df2/config.json"
date -u
export INK_LOG_SPEC=1
run_direct(){
    local arm=$1
    shift
    echo "DIRECT $arm $*"
    "$here/$arm/perf_inkling" "${args[@]}" "$@"
    date -u
}
for mode in serial pair; do run_direct "$mode" "${df2[@]}" --verify-parity; done
for n in 8192 31744;do run_direct serial --no-draft --niah "$n";done
i=0
for mode in serial pair pair serial;do
    i=$((i+1))
    echo "ARM $i $mode"
    nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
    run_direct "$mode" "${df2[@]}" --iters 128
    for n in 8192 31744;do run_direct "$mode" "${df2[@]}" --niah "$n";done
    for task in short types;do
        echo "HTTP $i $mode $task"
        flags=()
        if test "$task" = types;then flags=(--client "$client" --reasoning-effort none);fi
        bash "$serve" "$here/$mode" df2 "${flags[@]}"
        echo "ENDHTTP $i $mode $task"
    done
done
date -u
