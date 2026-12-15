#!/bin/bash
# Bounded replay on a private copy of the first buildable v0.4.8 integration.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
tree=$1
test "$(cat "$tree/.probe-root")" = 43ed07de0896ae25f42db94ab35f48ac8664dfef
cd "$tree"
date -u
mkdir -p "$d/.external"
export TMPDIR="$d/.external" CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
src=(crates/cuda/tests/pp_qwen4_parity.rs crates/cuda/src/engine.rs)
for p in "${src[@]}";do test ! -e "$p.s59";cp "$p" "$p.s59";done
trap 'for p in "${src[@]}";do mv "$p.s59" "$p";touch "$p";done' EXIT
sha256sum "${src[@]}" "$d/00-trace.py"
python3 "$d/00-trace.py"
sha256sum "${src[@]}"
/home/manuel/.cargo/bin/cargo test -p cuda --features cuda --no-default-features --locked --test pp_qwen4_parity --no-run 2>&1 |tee "$d/.external/build.txt"
bin=$(sed -n 's/^ *Executable tests\/pp_qwen4_parity.rs (\(.*\))/\1/p' "$d/.external/build.txt")
test -x "$bin"
sha256sum "$bin"
for graph in 0 1; do
    echo MODE NO_GRAPH "$graph"
    date -u
    rc=0
    QWEN4_NO_GRAPH=$graph timeout -k 10s 45s "$bin" qwen38_flash_next_pp_tp_end_to_end_parity --exact --test-threads=1 --nocapture || rc=$?
    echo EXIT "$rc"
    date -u
done
