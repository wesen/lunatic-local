#!/bin/bash
# Build cap alternatives from this source in an isolated archive. No GPU jobs here.
set -euo pipefail
cd "$1"
test -f .probe-root
date -u
cargo=/home/manuel/.cargo/bin/cargo
a=crates/cuda/src/mtp.rs
sha256sum crates/cuda/src/{mtp,runner,qwen4_dflash2,qwen4_runner}.rs
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
"$cargo" test --locked -p cuda --features cuda --lib df2_candidate_prior -- --test-threads=1
test ! -e "$a.gb8"
cp "$a" "$a.gb8"
trap 'mv "$a.gb8" "$a"; touch "$a"' EXIT
# Change only the cap on the second and third builds. Published sizes in 00-recall.py.
for cap in 36864 28672 61440; do
    sed -E "s/const CAP: usize = [0-9_]+;/const CAP: usize = $cap;/" "$a.gb8" > "$a"
    grep "const CAP: usize = $cap;" "$a"
    "$cargo" build --locked --no-default-features --features cuda --bin perf_inkling --bin lunatic-local
    mkdir "target/debug/$cap"
    cp target/debug/{perf_inkling,lunatic-local} "target/debug/$cap/"
    sha256sum "target/debug/$cap/"*
done
date -u
