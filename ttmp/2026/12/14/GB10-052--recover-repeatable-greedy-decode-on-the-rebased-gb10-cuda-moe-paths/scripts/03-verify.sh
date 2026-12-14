#!/bin/bash
# Re-run exactly the same PDL crossover with the four missing dependency waits added.
set -euo pipefail
date -u
d=$(realpath "$(dirname "$0")")
test "$(cat gb52-compile.rc)" = 0
(
    cd order52
    sha256sum crates/cuda/{cu/qsc_gemv.cu,tests/qsc_parity.rs}
    export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
    time /home/manuel/.cargo/bin/cargo test --locked --no-default-features --features cuda -p cuda --test qsc_parity -- --nocapture --test-threads=1
)
sed 's|merge50/target/release|order52/target/release|' "$d/01-isolate.sh" >"$d/.external/fixed.sh"
bash "$d/.external/fixed.sh" flint moe
date -u
