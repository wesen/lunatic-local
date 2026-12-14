#!/bin/bash
# Keep the original full-size launcher intact. A 512-token slot should exceed the 150-token prompt
# and force the tail into the last 34 positions reserved by the ordinary draft loop.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
bin=$here/probe-$1
shift
date -u
sha256sum "$bin" "$here/request.txt"
echo "MODE baseline"
"$bin" --model weights/q4 --draft weights/draft --ctx 512 --chunk 4096 --verify-parity --example "$here/request.txt" --iters 512 "$@"
date -u
