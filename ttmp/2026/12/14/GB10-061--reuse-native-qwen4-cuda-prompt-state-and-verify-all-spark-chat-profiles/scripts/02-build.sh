#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
test "$(cat final53/.probe-root)" = c7f0b780403ebb36ecc27d2c6511b5119cceae0d
if ! test -d cache61; then cp -a final53 cache61; fi
cd cache61
for path in crates/cuda/src/qwen4_runner.rs crates/cuda/src/flint.rs crates/serve/src/lib.rs crates/cuda/tests/tp2_qwen4_hf_parity.rs;do
    cp "$d/.external/$path" "$path"
    sha256sum "$path"
done
date -u
export CUDA_ARCHS=sm_121a
cargo=/home/manuel/.cargo/bin/cargo
"$cargo" build --release --locked --no-default-features --features cuda -p lunatic-local --bin lunatic-local
sha256sum target/release/lunatic-local
"$cargo" test --release --locked -p cuda --features cuda --lib -- --test-threads=1
"$cargo" test --release --locked -p cuda --features cuda --test tp2_qwen4_hf_parity native_prompt_restore -- --nocapture
date -u
