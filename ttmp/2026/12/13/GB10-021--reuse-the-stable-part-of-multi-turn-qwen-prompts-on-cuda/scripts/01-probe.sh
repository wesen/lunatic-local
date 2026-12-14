#!/bin/bash
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
bin="$here/probe-$1"
sha256sum "$bin" "$here/passage.txt"
for model in weights/dense/*.gguf weights/moe/*.gguf; do
    echo "INPUT $model"
    "$bin" --model "$model" --tp 1 --ctx 8192 --chunk 1024 --no-draft --prefix-test --probe-cache --passage "$here/passage.txt"
    date -u
done
