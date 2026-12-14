#!/bin/bash
# Exercise the production order statistics with rustc even on the non-CUDA host.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
p=crates/cuda/src/qwen4_dflash2.rs
sha256sum "$p"
rustc +1.90.0 --version
python3 - "$p" <<'PY' | rustc +1.90.0 --test --edition=2021 - -o "$here/.host33"
from pathlib import Path
import sys
s=Path(sys.argv[1]).read_text()
print('use std::collections::HashSet;')
print(s[s.index('const SL_STATIC'):s.index('const TOPK_CHUNKS')])
print(s[s.index('fn finish_qwen_prior'):s.index('impl Qwen4DFlash2')])
print(s[s.index('#[cfg(test)]'):])
PY
trap 'unlink "$here/.host33"' EXIT
"$here/.host33" --nocapture
rustfmt +1.90.0 --edition 2021 --emit stdout < "$p" > /dev/null
