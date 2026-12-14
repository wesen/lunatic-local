#!/bin/bash
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
bin=$here/probe-$1
shift
sha256sum "$bin" "$here/request.txt"
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
echo "MODE baseline"
"$bin" --model weights/q4 --draft weights/draft --ctx 16384 --chunk 4096 --verify-parity --example "$here/request.txt" "$@"
date -u
