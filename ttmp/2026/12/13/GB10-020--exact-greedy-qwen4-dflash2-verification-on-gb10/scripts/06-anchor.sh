#!/bin/bash
# From Spark parent. Only append instrumentation to a disposable private archive.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
date -u
cd "$1"
test -f .probe-root
src=crates/cuda/src/qwen4_runner.rs
test ! -e "$src.save20"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 LUNATIC_REQUIRE_GPU=1
cargo=/home/manuel/.cargo/bin/cargo
sha256sum "$src" crates/cuda/cu/qwen4_hc_ple.cu "$here/06-anchor.rs"
cp "$src" "$src.save20"
trap 'mv "$src.save20" "$src"; touch "$src"' EXIT
sed -i '/self.launch_hc_mix(\&lw.attn_hc,/a\            if l==0 {return Ok(());}' "$src"
grep 'if l==0 {return' "$src"
cat "$here/06-anchor.rs" >> "$src"
sha256sum "$src"
"$cargo" test -p cuda --locked --features cuda --lib gb20_anchor -- --nocapture --test-threads=1
date -u
