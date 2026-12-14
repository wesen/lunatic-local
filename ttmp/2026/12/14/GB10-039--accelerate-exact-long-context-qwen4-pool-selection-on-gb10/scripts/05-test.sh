#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
test "$(cat "$2.rc")" = 0
date -u
nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
"$d/.external/control"
for tool in memcheck racecheck synccheck;do
    /usr/local/cuda/bin/compute-sanitizer --tool "$tool" --error-exitcode 2 "$d/.external/control" brief
done
cd "$1"
test -f .probe-root
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 LUNATIC_REQUIRE_GPU=1
/home/manuel/.cargo/bin/cargo test --locked --no-default-features --features cuda -p cuda \
    --test qwen4_kernels -- --nocapture --test-threads=1
date -u
