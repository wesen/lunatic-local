#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$1/crates/cuda"
date -u
export LUNATIC_REQUIRE_GPU=1
prog=$here/$2/tp2_qwen35_parity
sha256sum "$prog"
name=qwen35_screened_logits_follow_graph_replay_after_prefill
for mode in eager screenoff graph; do
    echo "MODE $mode"
    rc=0
    case "$mode" in
        eager) Q35_NO_GRAPH=1 "$prog" "$name" --exact --nocapture || rc=$? ;;
        screenoff) LUNATIC_NO_Q6KP=1 "$prog" "$name" --exact --nocapture || rc=$? ;;
        graph) "$prog" "$name" --exact --nocapture || rc=$? ;;
    esac
    echo "RESULT $mode $rc"
done
date -u
if [[ "$2" != before ]]; then
    "$prog" --nocapture --test-threads=1
    "$here/$2/qsc_parity" --test-threads=1
fi
date -u
