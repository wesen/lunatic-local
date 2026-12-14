#!/bin/bash
# Run in lunatic-local. Locate applicable equations and signatures in the exact published reference.
set -euo pipefail
rev=c64a4600f9603ab41c2455845907d754b33c495b
date -u
git -C ../ninfer rev-parse "$rev"
for code in src/models/qwen4/session/context_execution.cpp src/models/qwen4/program/commit.cpp src/ops/sampling/kernels/distribution.cuh; do
    echo "$code"
    git -C ../ninfer show "$rev:$code" | sha256sum
    git -C ../ninfer grep -nE 'ledger.generated|count_builder.build|increment_token_counts_batch|count > 0.*presence_penalty' "$rev" -- "$code"
done
git grep -nE 'presence_penalty|sample_of\(|CudaSampleCfg \{' e2c5832 -- crates/serve/src/ crates/cuda/src/runner.rs
