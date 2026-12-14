#!/bin/bash
# Two visits to each server. ABBA gives both stacks the same mean position.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
server=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh
bin=$1/target/release
sample_load() {
    while true; do
        printf 'STAT %s ' "$(date +%s.%N)"
        head -1 /proc/stat
        printf 'GPU '
        nvidia-smi --query-gpu=timestamp,temperature.gpu,clocks.current.sm,power.draw,utilization.gpu,utilization.memory --format=csv,noheader,nounits
        printf 'ALLOC '
        nvidia-smi --query-compute-apps=used_memory --format=csv,noheader,nounits | sort -rn |paste -sd , -
        sleep 1
    done
}
for trial in a1 b1 b2 a2; do
    mode=plain
    if [[ $trial = b* ]]; then mode=llama; fi
    date -u
    echo "TRIAL $trial $mode"
    sample_load > "$here/$trial.stat" &
    watch_pid=$!
    trap 'kill -TERM "$watch_pid" 2>/dev/null || true' EXIT
    bash "$server" "$bin" moe "$mode" 8192 1 single > "$here/$trial.http" 2>&1
    kill -TERM "$watch_pid" 2>/dev/null || true
    wait "$watch_pid" || true
    trap - EXIT
    for name in "$trial.http" "$trial.stat"; do
        echo "BEGIN $name"
        cat "$here/$name"
        echo
        echo "END $name"
    done
done
date -u
