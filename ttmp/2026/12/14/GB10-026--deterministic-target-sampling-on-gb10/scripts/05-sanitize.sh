#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
bash "$here/01-test.sh" "$1" 2>&1 | tee "$here/05-latest.txt"
cd "$1"
testbin=$(sed -n 's/.*Running tests\/qwen4_kernels.rs (\(.*\))/\1/p' "$here/05-latest.txt")
test -x "$testbin"
sha256sum "$testbin"
export LUNATIC_REQUIRE_GPU=1
for tool in memcheck racecheck synccheck; do
    /usr/local/cuda/bin/compute-sanitizer --tool "$tool" --error-exitcode 2 \
        "$testbin" cuda_row_sampling --nocapture --test-threads=1
done
date -u
