#!/bin/bash
# Preserve original service and client arguments. Reverse order and repeat documents in process.
set -euo pipefail
client=$1/ttmp/2026/12/13/GB10-015--qwen4-with-native-nvfp4-and-dflash2-on-gb10/scripts/04-memory.py
api=$1/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh
date -u
sha256sum "$client" "$api"
python3 "$client" 0
for pair in a1 b1 b2 a2;do
    mode=plain
    if [[ "$pair" == b* ]]; then mode=df2; fi
    echo "TRIAL $pair $mode"
    bash "$api" sampled/target/release q4 "$mode" 32768 1 --client "$client" --with-server-pid
done
date -u
