#!/bin/bash
# The x86 host has no NVCC. Exercise ordinary no-device library and config paths.
set -euo pipefail
date -u
git rev-parse HEAD
uname -m
toolchain=$1
shift
cargo "$toolchain" --version
cargo "$toolchain" test "$@" --locked --no-default-features -p cuda -p gguf -p sidecar -p tokenizer -- --test-threads=1
date -u
