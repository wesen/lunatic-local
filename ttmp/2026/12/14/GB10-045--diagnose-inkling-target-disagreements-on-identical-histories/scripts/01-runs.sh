#!/bin/bash
# Isolate dense input, attention output, vocabulary projection and KV precision.
set -euo pipefail
tree=$1
window=$3
bin=$tree/target/debug/perf_inkling
test -f "$tree/.probe-root"
test "$(cat "$2.rc")" = 0
model=/home/manuel/data/inkling/models/Inkling-2-Mini
date -u
sha256sum "$bin" "$model"/{config.json,model.safetensors.index.json,tokenizer.json} df2/config.json
nvidia-smi --query-gpu=name,compute_cap,driver_version,utilization.gpu --format=csv
run() {
    local mask=$1
    shift
    if test "$window" = serial; then
        # Only during the first CPU-only link. A complete second build separates us from its first benchmark.
        test ! -e gb36-paired.rc
        grep -qx 'BUILD serial' gb36-paired.log
        if grep -qx 'BUILD pair' gb36-paired.log; then echo "END OF CPU WINDOW"; exit 4; fi
    fi
    date -u
    "$bin" --model "$model" --ctx 32768 --tp 1 --verify-parity --factors "$mask" "$@"
}
echo PROBE
run 15 --no-draft --probe-one
echo CONTROL
run 15 --draft df2 --both-histories
echo MATRIX
for mask in 15 0 1 2 4 8 14 13 11 7 3 5 6 9 10 12; do
    args=()
    if test "$mask" = 15 || test "$mask" = 0; then args=(--both-histories); fi
    run "$mask" --no-draft "${args[@]}"
done
date -u
