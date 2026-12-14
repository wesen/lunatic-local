#!/bin/bash
# Run in the parent of an isolated tree. Build the native CLI and server, verify explicit drafting.
set -euo pipefail
home=$(pwd)
cd "$1"
test -f .probe-root
date -u
sha256sum crates/cuda/{src/{runner,engine,runtime,qwen4_config,qwen4_dflash2}.rs,cu/{qwen4_dflash2,inkling2_mtp}.cu} crates/cli/src/bin/perf_inkling.rs crates/serve/src/lib.rs "$home/df2/config.json"
cargo=/home/manuel/.cargo/bin/cargo
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
"$cargo" build --locked --no-default-features --features cuda --bin perf_inkling --bin lunatic-local
sha256sum target/debug/{perf_inkling,lunatic-local}
bench=(target/debug/perf_inkling --tp 1 --ctx 32768 --model /home/manuel/data/inkling/models/Inkling-2-Mini --draft "$home/df2")
date -u
INK_LOG_SPEC=1 "${bench[@]}" --iters 128
date -u
INK_LOG_SPEC=1 "${bench[@]}" --verify-parity
date -u
