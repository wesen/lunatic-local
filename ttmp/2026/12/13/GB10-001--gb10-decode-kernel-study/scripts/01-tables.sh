#!/bin/bash
# Run from repo root. Generate the same header as Cargo without building dependencies.
set -eu
out=$(mktemp -d)
rustc --edition=2021 crates/cuda/build.rs -o "$out/build"
env -i CARGO_MANIFEST_DIR="$PWD/crates/cuda" OUT_DIR="$out" "$out/build" >/dev/null
cat "$out/qsc_tables.cuh"
