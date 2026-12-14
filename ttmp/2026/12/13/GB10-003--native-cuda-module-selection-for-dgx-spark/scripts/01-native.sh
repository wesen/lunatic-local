#!/bin/bash
# Start from the directory that contains the checkout named repo.
set -euo pipefail
cd repo
date -u
git rev-parse HEAD
sha256sum crates/cuda/{build.rs,src/{lib,runtime}.rs}
/home/manuel/.cargo/bin/rustc --version
/home/manuel/.cargo/bin/rustc --print cfg | grep -E 'target_(arch|os)'
/usr/local/cuda/bin/nvcc --version
time /home/manuel/.cargo/bin/cargo build --locked --release --no-default-features --features cuda --bin perf_inkling --bin lunatic-local
find target/release/build -path '*/out/cubins.rs' -exec grep -H 'pub const BUILD_SM:\|pub const EXTRA_SM:' {} \;
sha256sum target/release/{perf_inkling,lunatic-local}
./target/release/lunatic-local --version
date -u
