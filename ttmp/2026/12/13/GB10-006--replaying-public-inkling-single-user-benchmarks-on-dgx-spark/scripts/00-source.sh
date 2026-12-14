#!/bin/bash
# Fetch the benchmark as inert text. Check both the Git blob ID and the byte digest.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p sources
url=https://raw.githubusercontent.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark/2fe0eb57429013c0ccb1c6535339ae61a9e44d9a/bench/bench_inkling.py
file=sources/bench_inkling.py.txt
date -u
echo "$url"
if ! test -f "$file"; then
    curl -fsSL --retry 3 "$url" -o "$file"
fi
echo "28d851adc27b96b20fccb2d8b94cd7fde7a2852ef9aab10483509cbd0c64c8b9  $file" | sha256sum -c -
git hash-object "$file"
test "$(git hash-object "$file")" = 32f4da74d11b9924a7ef5e95c90fb45358fd0d34
python3 01-types.py
