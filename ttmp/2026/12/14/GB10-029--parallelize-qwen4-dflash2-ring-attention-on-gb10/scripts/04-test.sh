#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
date -u
cd "$1"; test -f .probe-root
sha256sum crates/cuda/{cu/qwen4_dflash2.cu,src/qwen4_dflash2.rs,tests/qwen4_kernels.rs}
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 LUNATIC_REQUIRE_GPU=1
/home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --test qwen4_kernels -- --nocapture --test-threads=1 2>&1 | tee "$here/04-latest.txt"
testbin=$(sed -n 's/.*Running tests\/qwen4_kernels.rs (\(.*\))/\1/p' "$here/04-latest.txt")
test -x "$testbin"
sha256sum "$testbin"
for tool in memcheck racecheck synccheck; do
    /usr/local/cuda/bin/compute-sanitizer --tool "$tool" --error-exitcode 2 \
        "$testbin" qwen4_draft_ring --nocapture --test-threads=1
done
date -u
