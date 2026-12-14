#!/bin/bash
# Start at the parent of the isolated tree passed as argument.
set -eu
cd "$1"
test -f .probe-root
date -u
sha256sum crates/cuda/{build.rs,src/{runner,runtime,lib}.rs,cu/inkling2_attn.cu} crates/cli/src/bin/perf_inkling.rs
time /home/manuel/.cargo/bin/cargo build --release --locked --no-default-features --features cuda --bin perf_inkling --bin lunatic-local
sha256sum target/release/{perf_inkling,lunatic-local}
date -u
