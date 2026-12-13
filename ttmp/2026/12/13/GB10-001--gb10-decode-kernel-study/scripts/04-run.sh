#!/bin/bash
set -eu
# Run in the parent of the remote clone.
model=/home/manuel/data/inkling/models/Inkling-2-Mini
bench=(repo/target/debug/perf_inkling --model "$model" --ctx 32768 --tp 1)
export INK_LOG_SPEC=1
case "$1" in
baseline)
  repo/target/debug/lunatic-local --version
  "${bench[@]}" --help
  "${bench[@]}" --no-draft --iters 128
  "${bench[@]}" --iters 128
  "${bench[@]}" --pp 512
  "${bench[@]}" --verify-parity
  ;;
profile)
  for mode in plain spec; do
    opt=()
    if [[ $mode = plain ]]; then opt=(--no-draft); fi
    nsys profile -t cuda --sample=none --cpuctxsw=none --cuda-graph-trace=node -o "$mode" "${bench[@]}" "${opt[@]}" --iters 128
    nsys stats --report cuda_gpu_kern_sum --format csv "$mode.nsys-rep" > "$mode.csv"
  done
  ;;
esac
