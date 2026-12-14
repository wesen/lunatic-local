#!/bin/bash
# Run all existing single-GPU controls plus the gather used by this change.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
p="$here/../../GB10-005--native-inkling-dflash2-drafting-on-gb10/scripts"
test -f "$1/.probe-root"
date -u
sha256sum "$1"/crates/cuda/src/{mtp,runner,qwen4_dflash2,qwen4_runner}.rs
bash "$p/11-tests.sh" "$1"
bash "$p/09-state.sh" "$1"
bash "$p/12-safety.sh" "$1"
perf=$1/target/debug/perf_inkling
model=/home/manuel/data/inkling/models/Inkling-2-Mini
for tool in memcheck synccheck; do
    echo "tool=$tool substring=mtp_shortlist_gather"
    INK_NO_WARMUP=1 INK_LOG_SPEC=1 /usr/local/cuda/bin/compute-sanitizer --tool "$tool" \
        --error-exitcode 1 --kernel-name kns=mtp_shortlist_gather \
        "$perf" --tp 1 --ctx 32768 --model "$model" --draft "$PWD/df2" --iters 16
done
"$perf" --tp 1 --ctx 32768 --model "$model" --draft "$PWD/df2" --verify-parity
date -u
