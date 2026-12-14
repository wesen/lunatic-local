#!/bin/bash
set -euo pipefail
cd "$1"
test -f .probe-root
date -u
sha256sum crates/cuda/src/{engine,runner,qwen35}.rs crates/serve/src/lib.rs
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build --locked -p lunatic-local --no-default-features --features cuda --bin lunatic-local --bin perf_qwen35
sha256sum target/debug/{lunatic-local,perf_qwen35}
date -u
