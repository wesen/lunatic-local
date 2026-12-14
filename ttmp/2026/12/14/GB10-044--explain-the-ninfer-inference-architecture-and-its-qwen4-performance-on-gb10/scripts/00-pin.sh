#!/bin/bash
# Read an existing public Git checkout without touching its branch or index.
set -euo pipefail
repo=$(realpath "$1")
root=$(realpath "$(dirname "$0")")
cd "$root"
engine=c64a4600f9603ab41c2455845907d754b33c495b
paper=218171ca023945861d64f5e4373499ab6d96a06e
for key in "$engine" "$paper";do
    git -C "$repo" show -s --format='%H %cI %s' "$key"
    git -C "$repo" rev-parse "$key:src" "$key:src/models/qwen4" "$key:docs/performance/qwen4-35b-a3b.md"
done
git -C "$repo" diff --stat "$engine" "$paper" -- src include apps CMakePresets.json cmake
mkdir -p .source
git -C "$repo" archive "$engine" src include apps cmake CMakeLists.txt CMakePresets.json docs/maintainer \
    docs/performance/methodology.md tests bench README.md | tar --transform='s/\.md$/.md.src/' -xf - -C .source
git -C "$repo" show "$paper:docs/performance/qwen4-35b-a3b.md" >.source/measurements.md.src
(cd .source && sha256sum measurements.md.src docs/maintainer/{engine-architecture,qwen4_exp-model,speculative-decoding}.md.src | sed 's/\.src$//')
git -C "$repo" log --format='%h %cs %s' -25 "$engine" -- src/models/qwen4 src/ops/sampling \
    src/ops/moe/routed_swiglu/cuda/nvfp4/dgx_spark src/ops/qwen4 |cut -c1-170
