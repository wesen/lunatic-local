#!/bin/bash
# Run separately from the time measurements. Copy the per-layer integer expert IDs plus descriptor count.
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
tree=$1
p=$tree/crates/cuda/src/qwen4_runner.rs
test -f "$tree/.probe-root"
test ! -e "$p.28"
test ! -e "$here/routes.bin"
cp "$p" "$p.28"
trap 'mv "$p.28" "$p"; touch "$p"' EXIT
sha256sum "$p" "$here/04-routing.py" "$here/00-probe.rs"
python3 "$here/04-routing.py" "$p"
bash "$here/00-harness.sh" "$tree" routes
"$here/probe-routes" --model weights/q4 --draft weights/draft --ctx 16384 --chunk 4096 \
    --verify-parity --example "$here/request.txt" --iters 2304 --penalty --routes "$here/routes.bin"
sha256sum "$here/routes.bin"
gzip -n -k "$here/routes.bin"
date -u
