#!/bin/bash
# Release controls. Run once per prefix, from the isolated workspace root.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
serve=$here/../../GB10-004--exact-greedy-verification-for-native-inkling/scripts/15-serve.sh
client=$here/../../GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/01-types.py
bin=$1/target/release
model=/home/manuel/data/inkling/models/Inkling-2-Mini
date -u
test -f "$1/.probe-root"
sha256sum "$bin"/{perf_inkling,lunatic-local}
export INK_LOG_SPEC=1
run_variant() {
    local mode=$1
    shift
    case "$mode" in
        full) INK_FULL_MTP=1 "$@" ;;
        compact) "$@" ;;
    esac
}
for mode in compact full; do
    echo "PARITY $mode"
    run_variant "$mode" "$bin/perf_inkling" --model "$model" --draft "$PWD/df2" --verify-parity --ctx 32768 --tp 1
done
i=0
for mode in full compact compact full; do
    i=$((i+1))
    echo "TG $i $mode"
    run_variant "$mode" "$bin/perf_inkling" --model "$model" --draft "$PWD/df2" --iters 128 --ctx 32768 --tp 1
    f="$2-$i-$mode.txt"
    test ! -e "$f"
    run_variant "$mode" bash "$serve" "$bin" df2 > "$f" 2>&1
    grep -E 'draft vocabulary:|^MEDIANS' "$f"
    sha256sum "$f"
done
for mode in full compact; do
    f="$2-types-$mode.txt"
    test ! -e "$f"
    echo "TYPES $mode"
    run_variant "$mode" bash "$serve" "$bin" df2 --client "$client" --reasoning-effort none > "$f" 2>&1
    grep -E 'draft vocabulary:|^C1_MEAN' "$f"
    sha256sum "$f"
done
date -u
