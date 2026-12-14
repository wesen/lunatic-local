#!/bin/bash
# Build a fresh release in the production overlay, then record binary hashes.
set -eu
cd probe
date -u
sha256sum crates/cuda/{build.rs,src/{runner,runtime,lib}.rs} crates/cli/src/bin/perf_inkling.rs
time /home/manuel/.cargo/bin/cargo build --release --locked --no-default-features --features cuda --bin perf_inkling --bin lunatic-local
sha256sum target/release/{perf_inkling,lunatic-local}
date -u
