#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
if test "$1" = probe;then
    python3 "$d/08-warm.py" probe
    exit
fi
wrap=merge50/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh
date -u
sha256sum "$0" "$d/08-warm.py" "$wrap"
for r in 1 2 3 4;do
    case "$r" in 1|4) tree=old50;; 2|3) tree=merge50;;esac
    echo BENCH q4df "$r" "$tree"
    bash "$wrap" "$tree/target/release" q4 df2 32768 1 --client "$d/08-warm.py" --with-server-pid
    echo ENDBENCH q4df "$r" "$tree"
done
date -u
