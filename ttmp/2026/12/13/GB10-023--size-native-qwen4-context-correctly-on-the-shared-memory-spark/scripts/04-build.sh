#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
date -u
sha256sum Cargo.lock crates/cli/src/bin/perf_inkling.rs crates/cli/src/lib.rs crates/cuda/build.rs crates/cuda/cu/inkling2_attn.cu crates/cuda/cu/inkling2_mtp.cu crates/cuda/cu/qwen4_common.cuh crates/cuda/cu/qwen4_dflash2.cu crates/cuda/src/engine.rs crates/cuda/src/lib.rs crates/cuda/src/mtp.rs crates/cuda/src/params.rs crates/cuda/src/qwen35.rs crates/cuda/src/qwen4_config.rs crates/cuda/src/qwen4_dflash2.rs crates/cuda/src/qwen4_runner.rs crates/cuda/src/runner.rs crates/cuda/src/runtime.rs crates/cuda/tests/common/mod.rs crates/cuda/tests/flint_kernels.rs crates/cuda/tests/kernels_smoke.rs crates/cuda/tests/mtp_spec.rs crates/cuda/tests/qsc_parity.rs crates/cuda/tests/qwen4_kernels.rs crates/cuda/tests/tp2_qwen35_parity.rs crates/cuda/tests/tp_comm.rs crates/serve/src/lib.rs crates/cuda/cu/qwen4_hc_ple.cu crates/cuda/cu/flint_ops.cu crates/cuda/src/flint.rs crates/cuda/src/qsc_cuda.rs crates/cuda/Cargo.toml crates/model/src/qwen35.rs crates/cli/src/bin/perf_qwen35.rs crates/cuda/src/qwen4.rs crates/cuda/src/qwen4_weights.rs
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build --locked -p lunatic-local --no-default-features --features cuda --bin perf_qwen4_cuda --bin lunatic-local --bin perf_inkling
sha256sum target/debug/{lunatic-local,perf_inkling,perf_qwen4_cuda}
r=crates/cuda/src/runtime.rs
q=crates/cuda/src/qwen4_runner.rs
test ! -e "$r.gb23" && test ! -e "$q.gb23"
sha256sum "$r" "$q" crates/cli/src/bin/perf_qwen4_cuda.rs
cp "$r" "$r.gb23"
cp "$q" "$q.gb23"
trap 'mv "$r.gb23" "$r"; mv "$q.gb23" "$q"; touch "$r" "$q"' EXIT
python3 "$here/04-observe.py"
sha256sum "$r" "$q"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build --locked -p lunatic-local --no-default-features --features cuda --bin perf_qwen4_cuda
cp target/debug/perf_qwen4_cuda "$here/perf-$2"
sha256sum "$here/perf-$2"
date -u
