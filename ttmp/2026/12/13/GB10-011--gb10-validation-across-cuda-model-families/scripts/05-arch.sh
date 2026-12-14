#!/bin/bash
# The same device compiler can produce the other release cubins from an ARM64 CPU.
# Check ELF symbol coverage without attempting to load 120a/86 modules on a GB10.
set -euo pipefail
cd "$1"
test -f .probe-root
date -u
cargo=/home/manuel/.cargo/bin/cargo
export CUDA_ARCHS=sm_120a,sm_86 CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
sha256sum crates/cuda/tests/{qsc_parity,flint_kernels,tp_comm,kernels_smoke,qwen4_kernels}.rs
/usr/local/cuda/bin/nvcc --version
echo 'CUDA_ARCHS=sm_120a,sm_86'
"$cargo" test --locked -p cuda --features cuda --no-run
"$cargo" test --locked -p cuda --features cuda --test kernels_smoke --test qsc_parity --test tp_comm --test flint_kernels --test qwen4_kernels -- embedded --test-threads=1
date -u
