#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
sdk=$(realpath ttmp/2026/12/14/GB10-054--integrate-the-v0-4-8-cuda-and-serving-changes-without-losing-gb10-results/scripts/.external/ci)
export PATH="$sdk/usr/bin:/home/manuel/.cargo/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$sdk/usr/lib/x86_64-linux-gnu"
date -u
sha256sum crates/vk/src/device.rs crates/vk/tests/probe.rs crates/model/src/qwen4_prefill.rs
cargo +1.90.0 test --locked -p vk --test probe info_uses_only_reported_memory_entries -- --exact
bash "$d/00-run.sh" suite
