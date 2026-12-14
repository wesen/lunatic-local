#!/bin/bash
# Run a read-only copy of the checkpoint and the saved ID fixture inside the pinned offline image.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
model=/home/manuel/data/inkling/models/Inkling-2-Mini
image=vllm/vllm-openai@sha256:c2dc759f5984f69c1e2418c6af7c26eb756f5ed2a8934c768ae1253645d1449e
fixed=$here/../../GB10-045--diagnose-inkling-target-disagreements-on-identical-histories/scripts/00-fixed.json
cd "$here"
sha256sum 01-math.sh 01-probe.py "$fixed"
date -u
base=(docker run --rm --network none --pull=never --cap-drop ALL --security-opt no-new-privileges
    --mount "type=bind,src=$model,dst=/model,readonly"
    --mount "type=bind,src=$here,dst=/work,readonly"
    --mount "type=bind,src=$fixed,dst=/fixed.json,readonly"
    -w /work --entrypoint python3)
if test "$1" = cpu;then
    "${base[@]}" --cpus=1 "$image" -B -u 01-probe.py cpu
else
    sha256sum 02-math.py
    "${base[@]}" --gpus all "$image" -B -u 01-probe.py cuda
    "${base[@]}" --gpus all "$image" -B -u 02-math.py "$@"
fi
date -u
