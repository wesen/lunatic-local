#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
tree="$here/.parse"
mkdir -p "$tree"
touch "$tree/.probe-root"
cp --parents crates/cuda/{src/qwen4_runner.rs,src/qwen4_dflash2.rs,cu/qwen4_dflash2.cu} \
  ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/scripts/00-probe.rs ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/00-build.sh ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/inputs.json "$tree"
bash "$here/00-record.sh" "$tree" check
python3 - <<'PY'
import numpy as np
print("numpy", np.__version__, np.argsort([0.1,0.9]),np.frombuffer(b'\x01\x00\x00\x00',dtype='<u4').tolist())
PY
