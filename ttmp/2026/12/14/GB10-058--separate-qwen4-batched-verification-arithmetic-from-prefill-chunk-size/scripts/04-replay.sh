#!/bin/bash
# Retain the original source control. Change the treatment to cover prefill and batch calls together.
set -euo pipefail
tree=$1
d=$(realpath "$(dirname "$0")")
g="$tree/ttmp/2026/12/14/GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/scripts"
b="$tree/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts"
test "$(cat "$tree/.probe-root")" = 8b837d615b95ff034d5ad6509f54ece990f24ddd
runner="$tree/crates/cuda/src/qwen4_runner.rs"
test ! -f "$runner.58"
cp "$runner" "$runner.58"
trap 'mv "$runner.58" "$runner"; touch "$runner"' EXIT
date -u
mkdir -p "$d/.external"
cp "$b/00-build.sh" "$d/.external/"
python3 "$tree/ttmp/2026/12/14/GB10-031--reconcile-native-qwen4-cuda-decoding-across-request-slots/scripts/05-tp1.py" "$g/00-probe.rs" "$d/.external/00-probe.rs"
python3 - "$d/.external/00-probe.rs" <<'PROBE'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
check="            anyhow::ensure!(text.len()<=64 && slots>1);"
assert s.count(check)==1
s=s.replace(check,'''            let n=std::env::args().skip_while(|a|a!="--control-len").nth(1).map(|x|x.parse::<usize>().unwrap()).unwrap_or(text.len());
            anyhow::ensure!(text.len()==46 && n>=text.len() && n<=runner.chunk && slots>1);
            let text: Vec<_>=text.into_iter().cycle().take(n).collect();
            println!("LENGTH {}",text.len());''')
p.write_text(s)
PROBE
for variant in old fixed; do
    cp "$runner.58" "$runner"
    if [[ $variant == old ]];then
        gzip -dc "$d/00-control.patch.gz" | (cd "$tree" && git apply -)
        test "$(git hash-object "$runner")" = ecfd9cb308c67c7abdbdb20933f19ed7b66c8542
    else
        gzip -dc "$d/04-joint.patch.gz" | (cd "$tree" && git apply -)
        test "$(git hash-object "$runner")" = 9e1833920596ba709329a3dbb4466c4ac223a66d
        (cd "$tree" && CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 /home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --lib native_qwen4_)
    fi
    sha256sum "$runner" "$g/02-instrument.py" "$g/04-force.py" "$d/01-probe.py"
    python3 "$g/02-instrument.py" "$runner"
    python3 "$g/04-force.py" "$runner"
    python3 "$d/01-probe.py" "$runner"
    bash "$d/.external/00-build.sh" "$tree" "$variant"
done
trial() {
    local label=$1 slots=$2 variant=$3 chunk=$4
    shift 4
    echo TEST "$label" "$variant" "$slots" "$chunk"
    date -u
    LUNATIC_SLOTS=$slots "$d/.external/probe-$variant" --model weights/q4 --draft weights/draft \
        --ctx 2048 --verify-parity --chunk "$chunk" "$@"
    echo ENDTEST
}
for mode in forced natural;do
    flags=()
    if test "$mode" = forced;then flags=(--pin-last);fi
    for slots in 2 8 64;do
        limits=(2048 64)
        if [[ $slots != 64 ]];then limits+=(4096);fi
        for cap in "${limits[@]}";do
            trial "$mode" "$slots" fixed "$cap" "${flags[@]}"
        done
    done
done
# First prompt longer than the minimum verifier allocation, last 4-way,
# and first unsplit row above the 512-row decision.
for n in 65 512 513;do
    trial "len$n" 2 old 2048 --control-len "$n"
    trial "len$n" 2 fixed "$n" --control-len "$n"
done
date -u
