#!/bin/bash
# Record an actual sampled history on GB10, with an optional final-window node capture.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
tree=$(realpath "$1")
test -f "$tree/.probe-root"
mode=$2
label=$3
test ! -e "$d/runs/$label"
run="$d/runs/$label"
mkdir -p "$run"
runner="$tree/crates/cuda/src/qwen4_runner.rs"
source33="$tree/ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/scripts"
inputs="$tree/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/inputs.json"
build="$tree/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/00-build.sh"
extract="$tree/ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts/02-extract.py"
date -u
sha256sum "$runner" "$d/01-instrument.py" "$source33/00-probe.rs" "$inputs" "$build" "$extract"
if [[ "$mode" == build ]]; then
    test ! -e "$runner.42"
    cp "$runner" "$runner.42"
    trap 'mv "$runner.42" "$runner"; touch "$runner"' EXIT
    python3 "$d/01-instrument.py" "$runner"
    cp "$build" "$d/00-build.sh"
    cp "$source33/00-probe.rs" "$d/"
    python3 "$source33/01-fixtures.py" "$inputs" "$d/messages"
    bash "$d/00-build.sh" "$tree" "$label"
fi
bin="$d/probe-${4:-$label}"
args=(--model weights/q4 --draft weights/draft --ctx 131072 --chunk 4096 --verify-parity --iters 65536
      --cases "$d/messages" --only long_decode_aime26_15 --seed-index 0)
sha256sum "$bin" weights/q4/config.json weights/draft/config.json
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
date -u
if [[ "$mode" == profile ]]; then
    test "$(cat gb42-gate.rc)" = 0
    nsys profile -t cuda --sample=none --cpuctxsw=none --cuda-graph-trace=node \
        --capture-range=cudaProfilerApi --capture-range-end=stop -o "$run/trace" \
        "$bin" "${args[@]}" --profile-tail 2>&1 | tee "$run/profile.txt"
    nsys stats --report cuda_gpu_kern_sum --format csv "$run/trace.nsys-rep" >"$run/summary.csv"
    sha256sum "$run"/{trace.nsys-rep,trace.sqlite,profile.txt,summary.csv}
    python3 "$extract" "$run" "$d/$label.json.gz"
else
    "$bin" "${args[@]}"
fi
date -u
