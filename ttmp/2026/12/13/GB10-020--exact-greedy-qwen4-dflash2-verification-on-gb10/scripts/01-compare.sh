#!/bin/bash
# CPU-only prepare and then run as separate tmux jobs. All 6 prompts use the stock token caps.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
date -u
bin=$here/expanded
sha256sum "$bin" weights/{q4,draft}/config.json
args=(--model weights/q4 --draft weights/draft --ctx 32768 --chunk 2048 --verify-parity)
for mode in "$@"; do
    echo "MODE $mode"
    date -u
    rc=0
    case "$mode" in
        baseline) "$bin" "${args[@]}" || rc=$? ;;
        m1) Q4_NO_HC_DOWN_M1=1 "$bin" "${args[@]}" || rc=$? ;;
        nosplit) Q4_NO_HC_DOWN_SK=1 "$bin" "${args[@]}" || rc=$? ;;
        qsa) Q4_NO_QSA_TC=1 "$bin" "${args[@]}" || rc=$? ;;
        m1qsa) Q4_NO_QSA_TC=1 Q4_NO_HC_DOWN_M1=1 "$bin" "${args[@]}" || rc=$? ;;
        dense) "$bin" "${args[@]}" --dense-bf16 || rc=$? ;;
        head) "$bin" "${args[@]}" --unembed-bf16 || rc=$? ;;
        bf16) "$bin" "${args[@]}" --bf16 || rc=$? ;;
        *) exit 1 ;;
    esac
    echo "STATUS $mode $rc"
done
date -u
