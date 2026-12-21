#!/usr/bin/env bash
# Run inside a tmux session on an idle DGX Spark. This is an isolated
# microbenchmark. The model-service qualification is DC-027's 05-live.py.
set -eu
cargo test --offline --locked --release -p cuda --features cuda --lib logit_jit::rows \
    -- --include-ignored --nocapture --test-threads=1
