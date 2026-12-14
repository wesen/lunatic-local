#!/bin/bash
# Cargo application stack on x86 without the CUDA and Vulkan compile-time backends.
set -euo pipefail
date -u
git rev-parse HEAD
cargo +1.90.0 --version
git diff --check 2f366c8..HEAD -- crates README.md
cargo +1.90.0 test --locked --no-default-features -p cuda -p gguf -p model -p quant -p serve -p sidecar -p tokenizer -p lunatic-local -- --test-threads=1
date -u
