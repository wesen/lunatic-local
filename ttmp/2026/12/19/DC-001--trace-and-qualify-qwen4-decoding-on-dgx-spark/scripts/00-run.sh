#!/bin/bash
# Run from the workspace root on a Spark with model and draft directories as arguments.
set -euo pipefail
d=$(dirname "$0")
cargo build --release --locked --no-default-features --features cuda -p lunatic-local --bin perf_qwen4_cuda
sha256sum "$1/config.json" "$1/model.safetensors.index.json" "$2/config.json"
target/release/perf_qwen4_cuda --model "$1" --draft "$2" --ctx 4096 --chunk 512 --qualify-rounds | tee "$d/replay.log"
python3 "$d/01-check.py" "$d/replay.log"
