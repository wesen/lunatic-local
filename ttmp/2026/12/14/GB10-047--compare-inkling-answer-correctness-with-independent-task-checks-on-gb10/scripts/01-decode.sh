#!/bin/bash
# One decode implementation for all answer channels, isolated from either inference server.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
model=/home/manuel/data/inkling/models/Inkling-2-Mini
image=vllm/vllm-openai@sha256:c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e
docker run --rm --pull=never --network none --cap-drop ALL --security-opt no-new-privileges \
    --mount "type=bind,src=$model,dst=/model,readonly" --mount "type=bind,src=$d,dst=/bench,readonly" \
    --entrypoint python3 -i "$image" -B -u /bench/01-answer.py "$1"
