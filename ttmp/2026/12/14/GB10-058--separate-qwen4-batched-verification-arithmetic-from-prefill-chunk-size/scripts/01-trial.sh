#!/bin/bash
# Run only against the private archive of 8b837d6. No production control flag is added.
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
(
    cd "$tree"
    CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 /home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --lib native_qwen4_
)
for variant in old fixed; do
    cp "$runner.58" "$runner"
    if [[ $variant == old ]];then
        gzip -dc "$d/00-control.patch.gz" | (cd "$tree" && git apply -)
        test "$(git hash-object "$runner")" = ecfd9cb308c67c7abdbdb20933f19ed7b66c8542
    else
        test "$(git hash-object "$runner")" = 0c5f967947c74a2249cd83f5fe84883bd1510210
    fi
    sha256sum "$runner" "$g/02-instrument.py" "$g/04-force.py" "$d/01-probe.py"
    python3 "$g/02-instrument.py" "$runner"
    python3 "$g/04-force.py" "$runner"
    python3 "$d/01-probe.py" "$runner"
    bash "$d/.external/00-build.sh" "$tree" "$variant"
done
for trial in forced natural;do
    flags=()
    if test "$trial" = forced;then flags=(--pin-last);fi
    for slots in 2 8 64;do
        for variant in old fixed;do
            limits=(2048 64)
            if [[ $slots != 64 && $variant == fixed ]];then limits+=(4096);fi
            for cap in "${limits[@]}";do
                echo TEST "$trial" "$variant" "$slots" "$cap"
                date -u
                LUNATIC_SLOTS=$slots "$d/.external/probe-$variant" --model weights/q4 --draft weights/draft \
                    --ctx 2048 --verify-parity --chunk "$cap" "${flags[@]}"
                echo ENDTEST
            done
        done
    done
done
date -u
