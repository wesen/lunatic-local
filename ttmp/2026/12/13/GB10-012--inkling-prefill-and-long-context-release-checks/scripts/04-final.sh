#!/bin/bash
# Repeat the measured follow-up on a completed, correctly delimited assistant turn.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
model=/home/manuel/data/inkling/models/Inkling-2-Mini
test -f "$1/.probe-root"
date -u
(
    cd "$1"
    sha256sum crates/cli/src/bin/perf_inkling.rs
    cargo=/home/manuel/.cargo/bin/cargo
    "$cargo" build --locked --release --no-default-features --features cuda --bin perf_inkling
    LUNATIC_REQUIRE_GPU=1 "$cargo" test --release --locked -p lunatic-local --no-default-features --features cuda --bin perf_inkling -- --test-threads=1
)
bash "$here/00-record.sh" "$1"
nvidia-smi --query-gpu=name,utilization.gpu,clocks.current.sm,power.draw --format=csv
export INK_LOG_SPEC=1
args=(--model "$model" --tp 1 --ctx 32768)
"$1/target/release/perf_inkling" "${args[@]}" --no-draft --pp 8192
for mode in df2 plain; do
    flags=(--no-draft)
    if [[ "$mode" = df2 ]]; then flags=(--draft "$PWD/df2"); fi
    for n in 31744 8192; do
        echo "CASE $mode $n"
        date -u
        "$here/trace" "${args[@]}" "${flags[@]}" --niah "$n"
        echo "STATUS $mode $n ok"
    done
done
date -u
