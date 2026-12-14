#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$here"
analysis=../../../13/GB10-020--exact-greedy-qwen4-dflash2-verification-on-gb10/scripts/03-analysis.py
base=../../GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts
python3 "$analysis" "$base/03-mixed.txt" 05-mixed.txt
python3 "$analysis" "$base/03-public.txt" 05-long.txt
