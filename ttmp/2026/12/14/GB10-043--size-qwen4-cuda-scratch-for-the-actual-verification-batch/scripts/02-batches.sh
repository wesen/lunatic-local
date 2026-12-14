#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
tree=$1
test -f "$tree/.probe-root"
runner="$tree/crates/cuda/src/qwen4_runner.rs"
test ! -e "$runner.43"
cp "$runner" "$runner.43"
trap 'mv "$runner.43" "$runner"; touch "$runner"' EXIT
date -u
cp "$tree/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/00-build.sh" "$d/00-build.sh"
(
    cd "$tree"
    CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 /home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --lib native_qwen4_verification_covers_active_slots
)
for build in old fixed;do
    if [[ "$build" == old ]]; then cp "$d/old.rs" "$runner"; else cp "$runner.43" "$runner";fi
    echo "BUILD $build"
    sha256sum "$runner" "$d/00-probe.rs" "$d/02-measure.rs" "$d/02-instrument.py"
    python3 "$d/02-instrument.py" "$runner"
    bash "$d/00-build.sh" "$tree" "$build"
done
args=(--model weights/q4 --draft weights/draft --ctx 2048 --verify-parity)
for slots in 2 8 64; do
    for build in old fixed;do
        echo "TRIAL $build $slots 2048"
        LUNATIC_SLOTS="$slots" "$d/probe-$build" "${args[@]}" --chunk 2048
    done
    echo "TRIAL fixed $slots 64"
    LUNATIC_SLOTS="$slots" "$d/probe-fixed" "${args[@]}" --chunk 64
done
date -u
