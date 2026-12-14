#!/bin/bash
# Build the exact same direct client twice. Only proposal coverage and updates differ.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
tree=$(realpath "$1")
test -f "$tree/.probe-root"
date -u
src="$tree/crates/cuda/src"
runner="$src/qwen4_runner.rs"
df="$src/qwen4_dflash2.rs"
test ! -e "$runner.33r" && test ! -e "$df.33r" || exit 1
cp "$runner" "$runner.33r"
cp "$df" "$df.33r"
trap 'mv "$runner.33r" "$runner"; mv "$df.33r" "$df"; touch "$runner" "$df"' EXIT
inputs="$tree/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/inputs.json"
build="$tree/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/00-build.sh"
python3 "$d/01-fixtures.py" "$inputs" "$d/messages"
sed -e 's/cargo build -p/cargo build --release -p/' -e 's@target/debug/@target/release/@g' "$build" >"$d/00-build.sh"
grep -q 'cargo build --release' "$d/00-build.sh"
sha256sum "$d/00-build.sh" "$build" "$d/00-probe.rs" "$inputs"
(
    cd "$tree"
    CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 /home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --lib qwen_prior_populates_every_projection_row
)
for mode in fill adapt; do
    if [[ "$mode" == fill ]]; then
        cp "$d/.fixture-test/u33/qwen4_runner.rs" "$runner"
        cp "$d/.fixture-test/u33/qwen4_dflash2.rs" "$df"
    else
        cp "$runner.33r" "$runner"
        cp "$df.33r" "$df"
    fi
    echo "BUILD $mode"
    sha256sum "$runner" "$df"
    bash "$d/00-build.sh" "$tree" "$mode"
    mkdir -p "$d/$mode"
    cp "$tree/target/release/lunatic-local" "$d/$mode/lunatic-local"
    sha256sum "$d/$mode/lunatic-local" "$d/probe-$mode"
done
date -u
