#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
model=weights/moe/Qwen3.6-35B-A3B-UD-IQ4_XS.gguf
date -u
sha256sum "$model" "$here/00-inspect.rs"
slim/target/release/lunatic-local info "$model" --ctx 8192 --slots 1 || echo "no budget for this layout"
cd "$1"
test -f .probe-root
sha256sum crates/{cuda,model}/src/qwen35.rs
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
tmp=crates/cuda/tests/gb16_inspect.rs
test ! -e "$tmp"
cp "$here/00-inspect.rs" "$tmp"
trap 'mv "$tmp" "$here/inspected.rs"' EXIT
/home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --test gb16_inspect -- --nocapture
date -u
