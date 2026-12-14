#!/bin/bash
# Once per clean tree using the original Cargo profile and --locked, no shader compiler.
set -euo pipefail
date -u
cd "$1"
test -f .probe-root
sha256sum Cargo.toml Cargo.lock crates/cuda/src/lib.rs crates/cuda/src/runtime.rs crates/cuda/build.rs crates/cuda/src/runner.rs crates/cli/src/bin/perf_inkling.rs crates/cuda/cu/inkling2_attn.cu crates/cuda/tests/kernels_smoke.rs crates/cuda/src/qwen4_config.rs crates/cuda/src/qwen4_runner.rs crates/cuda/src/qwen4_dflash2.rs crates/cuda/src/params.rs crates/cuda/cu/qwen4_common.cuh crates/cuda/cu/qwen4_dflash2.cu crates/cuda/cu/inkling2_mtp.cu crates/cuda/src/engine.rs crates/serve/src/lib.rs crates/cuda/tests/mtp_spec.rs crates/cuda/tests/qwen4_kernels.rs crates/cli/src/lib.rs crates/cuda/src/mtp.rs crates/cuda/tests/flint_kernels.rs crates/cuda/tests/qsc_parity.rs crates/cuda/tests/tp_comm.rs crates/cuda/src/qwen35.rs crates/cuda/tests/tp2_qwen35_parity.rs crates/cuda/tests/common/mod.rs crates/cuda/cu/qwen4_hc_ple.cu
cargo=/home/manuel/.cargo/bin/cargo
"$cargo" --version
time "$cargo" build --release --locked -p lunatic-local --no-default-features --features cuda \
    --bin perf_inkling --bin lunatic-local --bin perf_qwen4_cuda --bin perf_qwen35 --bin perf_flint --bin perf_qwen4
sha256sum target/release/{lunatic-local,perf_inkling,perf_qwen4_cuda,perf_qwen35,perf_flint,perf_qwen4}
date -u
