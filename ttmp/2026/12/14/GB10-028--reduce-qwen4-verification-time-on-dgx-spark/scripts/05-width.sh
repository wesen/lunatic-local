#!/bin/bash
# Independent of 04-routes.sh. The earlier harness excludes the ordinary model load.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
name=$1
date -u
sha256sum "$here/probe-$name" "$here/request.txt"
for width in 8 16; do
    if [[ "$width" == 8 ]]; then export Q4_NO_W16=1; else unset Q4_NO_W16; fi
    echo "MODE width$width"
    "$here/probe-$name" --model weights/q4 --draft weights/draft --ctx 16384 --chunk 4096 \
        --verify-parity --example "$here/request.txt" --iters 8192 --penalty --solo
done
date -u
