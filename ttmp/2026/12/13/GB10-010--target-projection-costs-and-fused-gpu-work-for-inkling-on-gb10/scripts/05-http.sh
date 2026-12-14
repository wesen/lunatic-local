#!/bin/bash
# Single binary. Same target and drafter. Interleave independent process launches.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
serve=$PWD/repo/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/15-serve.sh
bin=$1/target/debug
model=/home/manuel/data/inkling/models/Inkling-2-Mini
test -f "$1/.probe-root"
sha256sum "$bin"/{lunatic-local,perf_inkling}
date -u
export INK_LOG_SPEC=1
"$bin/perf_inkling" --model "$model" --draft "$PWD/df2" --verify-parity --ctx 32768 --tp 1
i=0
for mode in old four four old; do
    i=$((i+1))
    out="$2-$i-$mode.txt"
    echo "START $i $mode"
    test ! -e "$out"
    if test "$mode" = old; then
        GB10_ORIGINAL_CTRL=1 bash "$serve" "$bin" df2 >"$out" 2>&1
    else
        bash "$serve" "$bin" df2 >"$out" 2>&1
    fi
    sha256sum "$out"
    grep '^MEDIANS ' "$out"
done
date -u
