#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$here"
model=/home/manuel/data/inkling/models/Inkling-2-Mini
math=$(realpath ../../GB10-046--*/scripts/02-math.py)
results="$here/.external/dist"
mkdir -p "$results"
image=vllm/vllm-openai@sha256:c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e
date -u
sha256sum 01-reference.* "$math" 00-ids.json
docker run --rm --network none --pull=never --cap-drop ALL --security-opt no-new-privileges \
  --mount "type=bind,src=$model,dst=/model,readonly" \
  --mount "type=bind,src=$here,dst=/work,readonly" \
  --user "$(stat -c '%u:%g' "$results")" \
  --mount "type=bind,src=$results,dst=/out" \
  --mount "type=bind,src=$math,dst=/math.py,readonly" \
  -w /work --entrypoint python3 --gpus all "$image" -B -u 01-reference.py "$@"
date -u
