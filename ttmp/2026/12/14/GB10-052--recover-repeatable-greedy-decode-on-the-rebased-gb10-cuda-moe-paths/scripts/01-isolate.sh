#!/bin/bash
# Lock every launch option except INK_NO_PDL across two independent pairs.
set -euo pipefail
wrap=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh
date -u
sha256sum "$0" "$wrap"
for f in "$@";do
    r=0
    for no in 0 1 1 0;do
        r=$((r+1))
        echo TRIAL "$f" "$r" "$no"
        INK_NO_PDL=$no bash "$wrap" merge50/target/release "$f" plain 8192 1 single
        echo ENDTRIAL "$f" "$r" "$no"
    done
done
date -u
