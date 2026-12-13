#!/bin/bash
set -eu
b=(repo/target/debug/perf_inkling --model /home/manuel/data/inkling/models/Inkling-2-Mini --ctx 32768 --tp 1)
echo fixed
INK_NO_ADAPTIVE_SPEC=1 "${b[@]}" --verify-parity
echo bf16
"${b[@]}" --bf16 --kv-bf16 --verify-parity
