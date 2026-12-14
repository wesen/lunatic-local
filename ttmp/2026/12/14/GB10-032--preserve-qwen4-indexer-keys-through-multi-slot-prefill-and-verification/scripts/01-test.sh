#!/bin/bash
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
cd "$1"; test -f .probe-root
sha256sum crates/cuda/{src/qwen4_runner.rs,cu/qwen4_qsa.cu,tests/qwen4_kernels.rs,src/params.rs}
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 LUNATIC_REQUIRE_GPU=1
cargo=/home/manuel/.cargo/bin/cargo
case "$2" in
    before)
        if "$cargo" test --locked -p cuda --features cuda --test qwen4_kernels qwen4_indexer_pools -- --nocapture --test-threads=1 2>&1 | tee "$here/01-red.txt"; then
            echo "UNEXPECTED PASS"
            exit 1
        fi
        grep -q "indexer pool byte mismatch, batched=true" "$here/01-red.txt"
        echo "EXPECTED previous batched placement fails"
        ;;
    after)
        "$cargo" test --locked -p cuda --features cuda --test qwen4_kernels -- --nocapture --test-threads=1 2>&1 | tee "$here/01-green.txt"
        testbin=$(sed -n 's/.*Running tests\/qwen4_kernels.rs (\(.*\))/\1/p' "$here/01-green.txt")
        test -x "$testbin"
        sha256sum "$testbin"
        for tool in memcheck racecheck synccheck; do
            /usr/local/cuda/bin/compute-sanitizer --tool "$tool" --error-exitcode 2 \
                "$testbin" qwen4_indexer_pools --nocapture --test-threads=1
        done
        ;;
    *) exit 1 ;;
esac
date -u
