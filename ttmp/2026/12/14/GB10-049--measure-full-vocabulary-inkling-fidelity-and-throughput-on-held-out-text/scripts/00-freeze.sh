#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
src=$(realpath "$here/.external")
model=/home/manuel/data/inkling/models/Inkling-2-Mini
image=vllm/vllm-openai@sha256:c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e
date -u
sha256sum "$here"/00-{freeze.sh,windows.py}
docker run --rm --network none --pull=never --cap-drop ALL --security-opt no-new-privileges \
   --mount "type=bind,src=$model,dst=/model,readonly" --mount "type=bind,src=$here,dst=/bench,readonly" \
   -w /bench/.external --entrypoint python3 "$image" -B -u /bench/00-windows.py
date -u
