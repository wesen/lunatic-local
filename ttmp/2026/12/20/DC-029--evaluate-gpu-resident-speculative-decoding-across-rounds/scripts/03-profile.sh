#!/bin/bash
# From the checkout root. Use an empty output directory for a new series.
set -euo pipefail
here=$(dirname "$(realpath "$0")")
old=ttmp/2026/12/19
export PYTHONDONTWRITEBYTECODE=1
out=$1
mkdir "$out"
python3 - "$old"/DC-011*/scripts "$2" > "$out/panel.json" <<'PY'
import json, sys
from pathlib import Path
sys.path.insert(0,sys.argv[1])
import paired
rows=paired.questions(Path(sys.argv[2]))
design=paired.read(Path(sys.argv[1]) / "schedule.json")
print(json.dumps([[str(f["test"]), rows[f["test"]]["turns"][0]] for f in design["families"]]))
PY
perf=(target/release/perf_qwen4_cuda --model "$3" --draft "$4" --ctx 4096 --chunk 512
      --study-gaps --gap-prompts "$out/panel.json" --iters 64)
"${perf[@]}" > "$out/graph.txt"
Q4_NO_GRAPH=1 "${perf[@]}" > "$out/direct.txt"
nsys profile --sample=none --trace=cuda --cuda-graph-trace=graph --export=sqlite \
     -o "$out/nsys" "${perf[@]}" > "$out/profile.txt"
for arm in graph direct profile; do
    grep '^GAPS ' "$out/$arm.txt" | gzip -n > "$out/$arm.gz"
done
python3 "$old"/DC-010*/scripts/01-intervals.py "$out/nsys.sqlite" "$out/profile.txt" | gzip -n > "$out/intervals.gz"
python3 "$here/04-bound.py" "$out" | tee "$out/result.txt"
