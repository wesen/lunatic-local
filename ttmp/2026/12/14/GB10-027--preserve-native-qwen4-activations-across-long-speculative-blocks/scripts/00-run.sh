#!/bin/bash
set -euo pipefail
tree=$1
here=$(realpath "$(dirname "$0")")
base=$(realpath "$tree/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts")
# Reproduce through the first differing position only.
cd "$tree"
"$base/probe-states" --model ../weights/q4 --draft ../weights/draft --ctx 16384 --chunk 4096 --verify-parity --example "$base/request.txt" --iters 5684 --solo
