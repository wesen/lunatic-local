#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p sources
url=https://raw.githubusercontent.com/z-lab/dflash/1a3834c3bcadca24a3b996ef102ec8dd957514a0/dflash/model.py
echo "$url"
curl --retry 3 -fsSL "$url" -o sources/model.py.txt
blob=$(git hash-object --no-filters sources/model.py.txt)
echo "Git blob $blob"
test "$blob" = 532f83ff913abe05e5efacab9a3c18e9b0d3cd09
sha256sum sources/model.py.txt
grep -nE '^(def (_attention_mask|_grouped_dynamic_convolve)|class (Qwen3DFlashAttention|DFlash2DraftModel|CandidateSelector))' sources/model.py.txt
