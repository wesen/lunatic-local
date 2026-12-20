#!/bin/bash
# Run from an isolated Spark workspace containing the release binary.
set -euo pipefail
perf=(./perf_qwen4_cuda --model ../q4 --draft ../draft --ctx 4096 --chunk 512 --study-gaps --iters 64)
"${perf[@]}" > graphs.txt
Q4_NO_GRAPH=1 "${perf[@]}" > direct.txt
nsys profile --sample=none --trace=cuda --cuda-graph-trace=graph --export=sqlite -o gapprofile "${perf[@]}" > profiler.txt
grep '^GAPS ' profiler.txt > profiled.txt
python3 01-intervals.py gapprofile.sqlite profiled.txt > intervals.jsonl
python3 02-bound.py
