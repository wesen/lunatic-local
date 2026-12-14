#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$here"
model=/home/manuel/data/inkling/models/Inkling-2-Mini
image=vllm/vllm-openai@sha256:c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e
fixed=$(realpath ../../GB10-045--*/scripts/00-fixed.json)
math=$(realpath ../../GB10-046--*/scripts/02-math.py)
date -u
sha256sum 01-align.* "$fixed" "$math"
docker run --rm --network none --pull=never --cap-drop ALL --security-opt no-new-privileges \
    --mount "type=bind,src=$model,dst=/model,readonly" \
    --mount "type=bind,src=$here,dst=/work,readonly" \
    --mount "type=bind,src=$fixed,dst=/fixed.json,readonly" \
    --mount "type=bind,src=$math,dst=/math.py,readonly" \
    -w /work --entrypoint python3 --gpus all "$image" -B -u 01-align.py "$@"
date -u
