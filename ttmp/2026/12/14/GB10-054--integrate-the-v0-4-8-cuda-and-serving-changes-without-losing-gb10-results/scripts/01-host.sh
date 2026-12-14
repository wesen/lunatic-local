#!/bin/bash
# Accept either a staged tree during resolution or the resulting clean commit.
set -euo pipefail
date -u
git rev-parse HEAD
git write-tree
git diff --exit-code -- crates Cargo.toml Cargo.lock README.md
git diff --cached --check 9ce565ee775e8e487afc2bd94ff631d555b9a2e9 -- crates Cargo.toml Cargo.lock README.md
cargo +1.90.0 --version
cargo +1.90.0 test --locked --no-default-features -p cuda -p gguf -p model -p quant -p serve -p sidecar -p tokenizer -p lunatic-local --no-fail-fast -- --test-threads=1
date -u
