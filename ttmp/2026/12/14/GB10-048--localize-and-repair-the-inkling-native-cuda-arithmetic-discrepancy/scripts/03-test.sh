#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
date -u
cd "$1"
test -f .probe-root
sha256sum crates/cuda/cu/inkling2_{common.cuh,norm_res.cu,attn.cu} crates/cuda/tests/{kernels_smoke,oracle}.rs
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 LUNATIC_REQUIRE_GPU=1
cargo=/home/manuel/.cargo/bin/cargo
filter=inkling_clips_scaled_queries_and_relative_vectors
test_cmd=("$cargo" test --locked -p cuda --features cuda --test kernels_smoke)
if test "$2" = red;then
    if "${test_cmd[@]}" "$filter" -- --nocapture --test-threads=1 2>&1 |tee "$here/test-red.out";then
        echo UNEXPECTED_PASS;exit 1
    fi
    grep -F 'fused dim=128 t=0 head=0 j=0' "$here/test-red.out"
    echo EXPECTED_FAIL
else
    "${test_cmd[@]}" "$filter" -- --nocapture --test-threads=1 2>&1 |tee "$here/test-green.out"
    testbin=$(sed -n 's/.*Running tests\/kernels_smoke.rs (\(.*\))/\1/p' "$here/test-green.out")
    test -x "$testbin"
    sha256sum "$testbin"
    for tool in memcheck racecheck synccheck;do
        /usr/local/cuda/bin/compute-sanitizer --tool "$tool" --error-exitcode 2 \
            "$testbin" "$filter" --nocapture --test-threads=1
    done
    "$cargo" test --locked -p cuda --features cuda --test runner_parity --test kernels_smoke --test qsc_parity \
       --test mtp_spec -- --nocapture --test-threads=1
fi
date -u
