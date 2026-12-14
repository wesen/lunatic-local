#!/bin/bash
set -euo pipefail
date -u
cd "$1"; test -f .probe-root
sha256sum crates/cuda/{src/qwen4_runner.rs,src/params.rs,cu/qwen4_ops.cu,tests/qwen4_kernels.rs} crates/serve/{src/http.rs,tests/pure.rs}
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 LUNATIC_REQUIRE_GPU=1
cargo=/home/manuel/.cargo/bin/cargo
"$cargo" test --locked -p cuda --features cuda --lib presence -- --test-threads=1
"$cargo" test --locked -p cuda --features cuda --test qwen4_kernels -- --test-threads=1
"$cargo" test --locked -p serve --no-default-features --features cuda --test pure -- --test-threads=1
"$cargo" test --locked -p model --no-default-features --lib sample -- --test-threads=1
date -u
