#!/bin/bash
set -euo pipefail
d=repo/ttmp/2026/12/14/GB10-054--integrate-the-v0-4-8-cuda-and-serving-changes-without-losing-gb10-results/scripts
serve=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh
sha256sum "$0" "$serve" "$d/04-client.py" repo/ttmp/2026/12/14/GB10-051--separate-qwen3-reasoning-from-visible-answers-on-the-spark-http-server/scripts/02-http.py merge50/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts/05-client.py
for label in dense moe flint q4-plain q4-df2; do
    family=${label%-*}
    ctx=8192
    mode=plain
    if [[ $family == q4 ]]; then mode=${label#*-}; ctx=32768; fi
    for tree in pre54 merge54;do
        echo "TRIAL $label $tree"
        cat "$tree/.probe-root"
        bash "$serve" "$tree/target/release" "$family" "$mode" "$ctx" 1 --client "$d/04-client.py" "$label"
        echo "ENDTRIAL $label $tree"
    done
done
