#!/bin/bash
set -euo pipefail
sdk=$(realpath ttmp/2026/12/14/GB10-054--integrate-the-v0-4-8-cuda-and-serving-changes-without-losing-gb10-results/scripts/.external/ci)
export PATH="$sdk/usr/bin:/home/manuel/.cargo/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$sdk/usr/lib/x86_64-linux-gnu"
date -u
git rev-parse HEAD
sha256sum crates/{kernels/tests/inkling_ops.rs,vk/src/pipe.rs,vk/shaders/gemv_q8.comp}
cargo +1.90.0 test --locked -p kernels --test inkling_ops batched_m4_kernels_and_moe_dedup_match_cpu_ref -- --exact --nocapture
date -u
