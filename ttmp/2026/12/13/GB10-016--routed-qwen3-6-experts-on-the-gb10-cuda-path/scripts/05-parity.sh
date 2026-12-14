#!/bin/bash
set -euo pipefail
date -u
cd "$1"
test -f .probe-root
sha256sum crates/{cuda/tests/tp2_qwen35_parity.rs,cuda/src/qwen35.rs,model/src/qwen35.rs}
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 LUNATIC_REQUIRE_GPU=1
/home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --test tp2_qwen35_parity -- --nocapture --test-threads=1
date -u
