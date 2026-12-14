#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
date -u
for mode in old current bounded; do
    echo "MODE $mode"
    "$here/limit-$mode" --model weights/q4 --ctx 32768 --chunk 4096 --pp 512 --draft weights/draft
    date -u
done
