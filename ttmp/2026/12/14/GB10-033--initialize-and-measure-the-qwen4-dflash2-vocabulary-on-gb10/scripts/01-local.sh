#!/bin/bash
# Test injection against exactly the saved source, without changing live files or requiring CUDA.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
tree="$here/.fixture-test/tree"
mkdir -p "$tree/crates/cuda/src"
touch "$tree/.probe-root"
cp --parents crates/cli/src/bin/perf_qwen4_cuda.rs crates/cuda/src/{qwen4_dflash2,qwen4_runner}.rs \
  ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/00-build.sh ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/inputs.json "$tree/"
git show 397a5f5:crates/cuda/src/qwen4_dflash2.rs > "$tree/crates/cuda/src/qwen4_dflash2.rs.33base"
python3 "$here/01-fixtures.py" "$tree/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/inputs.json" "$here/.fixture-test"
bash "$here/01-matrix.sh" "$tree" check
