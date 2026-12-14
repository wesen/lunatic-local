#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
tree=$1
test -f "$tree/.probe-root"
source="$tree/ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/scripts"
cp "$tree/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/00-build.sh" "$d"
cp "$source/00-probe.rs" "$d"
python3 "$source/01-fixtures.py" "$tree/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/inputs.json" "$d/messages"
bash "$d/00-build.sh" "$tree" control
args=(--model weights/q4 --draft weights/draft --ctx 8192 --chunk 4096 --verify-parity --iters 128 --cases "$d/messages"
      --only long_decode_aime26_01,scenario_code_python,scenario_story_zh_dialogue,scenario_structured_jsonl)
run() {
    local label=$1 logging=$2
    shift 2
    echo "POLICY $label"
    date -u
    INK_LOG_SPEC=$logging "$d/probe-control" "${args[@]}" "$@"
    echo "ENDPOLICY"
}
run ordinary 1 --no-draft
run quiet 0
run observed 1
date -u
