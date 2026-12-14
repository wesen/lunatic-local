#!/bin/bash
# Compile an independent release tree. Do not change it between the benchmark launches.
set -euo pipefail
cd "$1"
test -f .probe-root
date -u
sha256sum crates/cuda/src/lib.rs crates/cuda/src/runtime.rs crates/cuda/build.rs crates/cuda/src/runner.rs crates/cli/src/bin/perf_inkling.rs crates/cuda/cu/inkling2_attn.cu crates/cuda/tests/kernels_smoke.rs crates/cuda/src/qwen4_config.rs crates/cuda/src/qwen4_runner.rs crates/cuda/src/qwen4_dflash2.rs crates/cuda/src/params.rs crates/cuda/cu/qwen4_common.cuh crates/cuda/cu/qwen4_dflash2.cu crates/cuda/cu/inkling2_mtp.cu crates/cuda/src/engine.rs crates/serve/src/lib.rs crates/cli/src/lib.rs crates/cuda/src/mtp.rs
time /home/manuel/.cargo/bin/cargo build --release --locked --no-default-features --features cuda --bin perf_inkling --bin lunatic-local
sha256sum target/release/{perf_inkling,lunatic-local}
date -u
