#!/bin/bash
# The two source trees were extracted from pinned commits. Build only measurement binaries.
set -euo pipefail
cargo=/home/manuel/.cargo/bin/cargo
date -u
"$cargo" --version
for tree in "$@";do
    echo RELEASE "$tree"
    (
        cd "$tree"
        cat .probe-root
        sha256sum Cargo.toml Cargo.lock crates/{cli/src/bin/perf_inkling.rs,cuda/src/{qwen4*.rs,engine.rs,qsc_cuda.rs,runner.rs,flint.rs,qwen35.rs},serve/src/{lib.rs,http.rs},cuda/cu/{qwen4_*.cu,flint_ops.cu}}
        time "$cargo" build --release --locked --no-default-features --features cuda -p lunatic-local \
            --bin lunatic-local --bin perf_inkling --bin perf_qwen35 --bin perf_flint \
            --bin perf_qwen4 --bin perf_qwen4_cuda
        sha256sum target/release/{lunatic-local,perf_inkling,perf_qwen35,perf_flint,perf_qwen4,perf_qwen4_cuda}
    )
    date -u
done
