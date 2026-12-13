#!/bin/bash
set -eu
b=(repo/target/debug/perf_inkling --model /home/manuel/data/inkling/models/Inkling-2-Mini --ctx 32768 --tp 1)
echo repeat
"${b[@]}" --verify-parity
echo disable-pdl
INK_NO_PDL=1 "${b[@]}" --verify-parity
echo bf16-kv
"${b[@]}" --kv-bf16 --verify-parity
echo pp4096
"${b[@]}" --pp 4096
