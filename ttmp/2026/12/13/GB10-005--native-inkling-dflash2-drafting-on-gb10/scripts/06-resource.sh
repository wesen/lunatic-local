#!/bin/bash
# A hardware-specific secondary source identified after the generic draft failed.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p sources
file=sources/tensorfold-inco.patch.txt
url=https://raw.githubusercontent.com/tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark/2fe0eb57429013c0ccb1c6535339ae61a9e44d9a/tensorfold/patches/0018-mini-dflash2-drafter.patch
date -u
echo "$url"
if ! test -f "$file"; then curl -fsSL --retry 3 "$url" -o "$file"; fi
sha256sum "$file"
test "$(git hash-object "$file")" = 9afd1468537a193de88980617aba06f5968c5a40
grep -n -E 'target\.embed_norm|kernel.*float|is_causal false' "$file" |cut -d: -f1
