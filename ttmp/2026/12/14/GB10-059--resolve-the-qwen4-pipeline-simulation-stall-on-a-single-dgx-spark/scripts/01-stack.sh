#!/bin/bash
# Run our own test as GDB's child. Keep arguments and unrelated processes out of the trace.
set -euo pipefail
tree=$1
d=$(realpath "$(dirname "$0")")
test "$(cat "$tree/.probe-root")" = 43ed07de0896ae25f42db94ab35f48ac8664dfef
cd "$tree"
mkdir -p "$d/.external"
export TMPDIR="$d/.external" CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
date -u
sha256sum crates/cuda/src/engine.rs crates/cuda/tests/pp_qwen4_parity.rs
/home/manuel/.cargo/bin/cargo test -p cuda --features cuda --no-default-features --locked --test pp_qwen4_parity --no-run 2>&1 |tee "$d/.external/plain.txt"
bin=$(sed -n 's/^ *Executable tests\/pp_qwen4_parity.rs (\(.*\))/\1/p' "$d/.external/plain.txt")
test -x "$bin"
sha256sum "$bin"
date -u
rc=0
timeout -s INT -k 10s 45s gdb -q -nx -batch -ex "set print frame-arguments none" -ex "set print thread-events off" -ex run -ex "thread apply all bt" \
    --args "$bin" qwen38_flash_next_pp_tp_end_to_end_parity --exact --test-threads=1 --nocapture || rc=$?
echo EXIT "$rc"
date -u
