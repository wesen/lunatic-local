#!/bin/bash
# A clean process per setting makes the connection count visible before cuInit.
set -euo pipefail
tree=$1
d=$(realpath "$(dirname "$0")")
test "$(cat "$tree/.probe-root")" = 43ed07de0896ae25f42db94ab35f48ac8664dfef
cd "$tree"
date -u
mkdir -p "$d/.external"
export TMPDIR="$d/.external" CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
sha256sum crates/cuda/src/qwen4.rs crates/cuda/tests/pp_qwen4_parity.rs
/home/manuel/.cargo/bin/cargo test -p cuda --features cuda --no-default-features --locked --test pp_qwen4_parity --no-run 2>&1 |tee "$d/.external/queues.txt"
bin=$(sed -n 's/^ *Executable tests\/pp_qwen4_parity.rs (\(.*\))/\1/p' "$d/.external/queues.txt")
test -x "$bin"
sha256sum "$bin"
# 32 is the driver limit. Four ranks create twelve regular streams in this test.
# Eight is the documented default without MPS.
for connections in 32 12 8;do
    echo QUEUES "$connections"
    date -u
    rc=0
    CUDA_DEVICE_MAX_CONNECTIONS=$connections CUDA_DEVICE_MAX_COPY_CONNECTIONS=$connections \
        timeout -k 10s 90s "$bin" qwen38_flash_next_pp_tp_end_to_end_parity --exact --test-threads=1 --nocapture || rc=$?
    echo EXIT "$rc"
    date -u
done
