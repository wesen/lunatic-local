#!/bin/bash
# Reuse the original regression with the explicit DFlash2 loader. Check both positions.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
fixture=$here/../../GB10-004--exact-greedy-verification-for-native-inkling/scripts/11-state.rs
cd "$1"
test -f .probe-root
date -u
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
cargo=/home/manuel/.cargo/bin/cargo
python3 - "$fixture" <<'PY'
from pathlib import Path
import sys
src = Path(sys.argv[1]).read_text()
draft = (Path.cwd().parent / "df2").resolve()
old = "InklingCuda::open(model, 32768, 4096, true)?"
new = f'InklingCuda::open_on_device_with_slots(model, Some(Path::new("{draft}")), cuda::runtime::Device::get(0)?, 32768, 4096, cuda::CudaOpts::fast(true), 1)?'
assert src.count(old) == 1
src = src.replace(old,new).replace('let position = runner.pos();','let position = runner.pos(); assert_eq!(runner.mtp_len(), position);')
Path("crates/cuda/tests/gb10_df2_state.rs").write_text(src)
PY
sha256sum crates/cuda/src/{runner,qwen4_dflash2,engine}.rs crates/cuda/tests/gb10_df2_state.rs
"$cargo" test --locked -p cuda --features cuda --test gb10_df2_state -- --nocapture --test-threads=1
date -u
