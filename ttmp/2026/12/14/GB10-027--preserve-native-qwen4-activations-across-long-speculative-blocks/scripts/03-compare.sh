#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
bin=$here/probe-$1
shift
date -u
sha256sum "$bin" "$here/request.txt"
echo "MODE baseline"
"$bin" --model weights/q4 --draft weights/draft --ctx 16384 --chunk 4096 --verify-parity --example "$here/request.txt" "$@"
date -u
