#!/bin/bash
# From the workspace parent, use the two final binaries produced by 08-release.sh.
set -euo pipefail
bin="$1/target/release/perf_inkling"
model=/home/manuel/data/inkling/models/Inkling-2-Mini
export INK_LOG_SPEC=1
date -u
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
sha256sum "$bin" "$model/config.json" "$model/tokenizer.json" df2/config.json
"$bin" --help | grep -- '--draft'
run_bench() {
    "$bin" --ctx 32768 --tp 1 --model "$model" "$@"
}
run_bench --draft "$PWD/df2" --verify-parity
run_bench --verify-parity
# Counterbalance linear time drift with forward and reversed order.
for mode in plain dspark df2 df2 dspark plain; do
    date -u
    case "$mode" in
        plain) run_bench --no-draft --iters 128 ;;
        df2) run_bench --draft "$PWD/df2" --iters 128 ;;
        dspark) run_bench --iters 128 ;;
    esac
done
date -u
