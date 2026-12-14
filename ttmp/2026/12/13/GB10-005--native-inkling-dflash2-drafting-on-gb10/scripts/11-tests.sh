#!/bin/bash
# Run on the Spark from the parent of the diagnostic tree. Tests run serially on GPU 0.
set -euo pipefail
root=$PWD
cd "$1"
test -f .probe-root
date -u
cargo=/home/manuel/.cargo/bin/cargo
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 LUNATIC_REQUIRE_GPU=1
sha256sum crates/cuda/src/{runner,engine,qwen4_dflash2}.rs crates/cuda/tests/{mtp_spec,qwen4_kernels}.rs crates/cli/src/lib.rs
"$cargo" test --locked -p cuda --features cuda --lib --test kernels_smoke --test mtp_spec --test runner_parity --test qwen4_kernels -- --test-threads=1
"$cargo" test --locked -p lunatic-local --no-default-features --features cuda --lib -- --test-threads=1
"$cargo" build --locked --no-default-features --features cuda --bin perf_inkling --bin lunatic-local
model=/home/manuel/data/inkling/models/Inkling-2-Mini
cli=target/debug/lunatic-local
perf=target/debug/perf_inkling
"$cli" serve --help | grep -- '--draft'
"$perf" --help | grep -- '--draft'
# No successful listeners expected. Bind only loopback and use an OS-assigned port.
if out=$(timeout 30 "$cli" serve "$model" --tp 1 --slots 2 --host 127.0.0.1 --port 0 --ctx 32768 --draft "$root/df2" 2>&1); then exit 1; fi
echo "$out"
grep -q 'Inkling DFlash2 requires one slot' <<< "$out"
if "$perf" --model "$model" --draft "$model" --iters 3; then exit 1; fi
"$perf" --model "$model" --draft "$model" --no-draft --iters 3
date -u
