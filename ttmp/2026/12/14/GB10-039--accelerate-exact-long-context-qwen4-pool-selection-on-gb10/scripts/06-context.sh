#!/bin/bash
# Same release CLI, temporary test-only driver, and AIME-15 schedule as the sparse-vocabulary screen.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
test "$(cat gb39-test.rc)" = 0
test "$(cat gb38-test.rc)" = 0
s="$d/.external/comparison"
mkdir -p "$s"
inputs=ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/inputs.json
templates=repo/ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/scripts
builder=repo/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/00-build.sh
date -u
sha256sum "$templates"/{00-probe.rs,01-fixtures.py} "$builder" "repo/$inputs"
python3 "$templates"/01-fixtures.py "repo/$inputs" "$s/messages"
cp "$templates/00-probe.rs" "$s/"
sed -e 's/cargo build -p/cargo build --release -p/' -e 's@target/debug/@target/release/@g' "$builder" >"$s/build.sh"
for tree in hc38 score39;do
    cat "$tree/.probe-root"
    mkdir -p "$tree/$(dirname "$inputs")"
    if test ! -e "$tree/$inputs";then cp "repo/$inputs" "$tree/$inputs";fi
    cmp "$tree/$inputs" "repo/$inputs"
    sha256sum "$tree"/crates/cuda/{cu/qwen4_qsa.cu,cu/qwen4_hc_ple.cu,src/qwen4_runner.rs}
    bash "$s/build.sh" "$tree" "$tree"
done
for mode in eager graph;do
    if test "$mode" = eager; then
        runs=(a1 b1)
        export Q4_NO_GRAPH=1
        limit=4096
    else
        runs=(a1 b1 b2 a2)
        export Q4_NO_GRAPH=0
        limit=16384
    fi
    for trial in "${runs[@]}";do
        tree=hc38; if [[ "$trial" == b* ]];then tree=score39;fi
        echo "TRIAL $mode $trial $tree"
        date -u
        nvidia-smi --query-gpu=name,utilization.gpu,clocks.current.sm,power.draw --format=csv
        "$s/probe-$tree" --model weights/q4 --draft weights/draft --ctx 131072 --chunk 4096 \
            --verify-parity --cases "$s/messages" --seed-index 1 --iters "$limit" --only long_decode_aime26_15
        echo ENDTRIAL
    done
    date -u
done
