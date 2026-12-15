#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
tree=$1
test "$(cat "$tree/.probe-root")" = 43ed07de0896ae25f42db94ab35f48ac8664dfef
cd "$tree"
date -u
mkdir -p "$d/.external"
export TMPDIR="$d/.external" CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
src=(crates/cuda/tests/pp_qwen4_parity.rs crates/cuda/src/engine.rs crates/cuda/src/tp.rs)
for p in "${src[@]}";do test ! -e "$p.t59";cp "$p" "$p.t59";done
trap 'for p in "${src[@]}";do mv "$p.t59" "$p";touch "$p";done' EXIT
build(){
    for p in "${src[@]}";do cp "$p.t59" "$p";done
    python3 "$d/05-watch.py" "$@"
    /home/manuel/.cargo/bin/cargo test -p cuda --features cuda --no-default-features --locked --test pp_qwen4_parity --no-run 2>&1 |tee "$d/.external/watch.txt"
    bin=$(sed -n 's/^ *Executable tests\/pp_qwen4_parity.rs (\(.*\))/\1/p' "$d/.external/watch.txt")
    test -x "$bin"
    sha256sum "$bin"
}
case_run(){
    echo CONTROL "$@"
    date -u
    rc=0
    CUDA_DEVICE_MAX_CONNECTIONS=$2 CUDA_DEVICE_MAX_COPY_CONNECTIONS=$2 QWEN4_NO_AUX_STREAM=$3 \
        timeout -k 10s 60s "$bin" qwen38_flash_next_pp_tp_end_to_end_parity --exact --test-threads=1 --nocapture || rc=$?
    echo EXIT "$rc"
    date -u
}
build
case_run ordinary 8 0
case_run noaux 8 1
case_run high 32 0
build --kernel
case_run mapped 8 0
