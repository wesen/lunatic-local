#!/bin/bash
# Use a new server for every first request. ABBA balances order per family.
set -euo pipefail
api=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh
date -u
for family in dense moe; do
    for pair in a1 b1 b2 a2; do
        tree=routed
        if [[ "$pair" == b* ]]; then tree=sampled; fi
        echo "TRIAL $family $pair $tree"
        head -1 /proc/stat
        bash "$api" "$tree/target/release" "$family" plain 8192 1 long
        head -1 /proc/stat
    done
done
date -u
