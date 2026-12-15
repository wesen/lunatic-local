#!/bin/bash
# Keep the same assertions during the stream-order control or a complete target test.
set -euo pipefail
tree=$1
choice=$2
d=$(realpath "$(dirname "$0")")
test "$(cat "$tree/.probe-root")" = 43ed07de0896ae25f42db94ab35f48ac8664dfef
cd "$tree"
mkdir -p "$d/.external"
export TMPDIR="$d/.external" CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
src=crates/cuda/src/qwen4.rs
test ! -e "$src.s59"
cp "$src" "$src.s59"
trap 'mv "$src.s59" "$src"; touch "$src"' EXIT
date -u
sha256sum "$src" crates/cuda/tests/pp_qwen4_parity.rs
case "$choice" in
    async) python3 "$d/02-async.py";;
    scratch) gzip -dc "$d/03-scratch.patch.gz" |git apply -;;
    *) exit 2;;
esac
sha256sum "$src"
/home/manuel/.cargo/bin/cargo test -p cuda --features cuda --no-default-features --locked --test pp_qwen4_parity --no-run 2>&1 |tee "$d/.external/build-$choice.txt"
bin=$(sed -n 's/^ *Executable tests\/pp_qwen4_parity.rs (\(.*\))/\1/p' "$d/.external/build-$choice.txt")
test -x "$bin"
sha256sum "$bin"
for graph in 0 1;do
    date -u
    echo MODE "$choice" NO_GRAPH "$graph"
    rc=0
    QWEN4_NO_GRAPH=$graph timeout -k 10s 90s "$bin" qwen38_flash_next_pp_tp_end_to_end_parity --exact --test-threads=1 --nocapture || rc=$?
    echo EXIT "$rc"
    date -u
done
if test "$choice" = scratch;then
    echo COMPLETE_TARGET
    timeout -k 10s 180s "$bin" --test-threads=1 --nocapture
    date -u
fi
