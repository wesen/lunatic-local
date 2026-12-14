#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
date -u
bin="$here/perf-$1"
sha256sum "$bin"
shift
for mode in "$@"; do
    echo "MODE $mode"
    flags=(--no-draft)
    if [[ $mode == df2 ]]; then flags=(--draft weights/draft); fi
    "$bin" --model weights/q4 --ctx 32768 --chunk 4096 --pp 512 "${flags[@]}"
    date -u
done
