#!/bin/bash
# Single-slot, diagnostic GPU build. Logs include each request's token stream.
set -euo pipefail
work=$(pwd)
tree=$(realpath "$1")
here=$(realpath "$(dirname "$0")")
test -f "$tree/.probe-root"
source33="$tree/ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/scripts"
inputs="$tree/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/inputs.json"
original="$tree/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/00-build.sh"
paths=("$tree"/crates/cuda/{src/qwen4_runner.rs,src/qwen4_dflash2.rs,cu/qwen4_dflash2.cu})
date -u
sha256sum "${paths[@]}" "$here/00-trace.py" "$source33/00-probe.rs" "$original" "$inputs"
for f in "${paths[@]}"; do test ! -e "$f.34"; done
for f in "${paths[@]}"; do cp "$f" "$f.34"; done
restore(){
    for f in "${paths[@]}"; do mv "$f.34" "$f"; touch "$f"; done
}
trap restore EXIT
python3 "$here/00-trace.py" "$tree"
sha256sum "${paths[@]}"
if [ "${2:-}" = check ]; then
    for f in "${paths[@]:0:2}";do rustfmt +1.90.0 --edition 2021 --emit stdout < "$f" >/dev/null;done
    exit 0
fi
cp "$original" "$here/00-build.sh"
cp "$source33/00-probe.rs" "$here/"
python3 "$source33/01-fixtures.py" "$inputs" "$here/messages"
bash "$here/00-build.sh" "$tree" capture
cd "$here"
run(){
    local key=$1 seed=$2 cap=$3
    shift 3
    test ! -e trace.bin && test ! -e "$key.bin.gz" || exit 3
    echo "GROUP $key $seed $cap $*"
    date -u
    Q4_NO_W16=1 "$here/probe-capture" --model "$work/weights/q4" --draft "$work/weights/draft" \
        --ctx 8192 --chunk 4096 --verify-parity --iters "$cap" --cases "$here/messages" --seed-index "$seed" "$@"
    mv trace.bin "$key.bin"
    wc -c "$key.bin"
    sha256sum "$key.bin"
    gzip -n "$key.bin"
    sha256sum "$key.bin.gz"
    echo "ENDGROUP $key"
    date -u
}
run fit 0 1024
run test 1 1024
run beyond 2 4096 --only aime,scenario_code_python,scenario_story_zh_dialogue,scenario_structured_csv
