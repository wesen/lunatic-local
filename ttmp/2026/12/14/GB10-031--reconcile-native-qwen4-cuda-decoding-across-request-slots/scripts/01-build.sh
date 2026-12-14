#!/bin/bash
# Reuse the established GB10-024 injection point in a disposable GPU build tree.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
tree=$1
variant=$2
test -f "$tree/.probe-root"
original="$tree/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/00-build.sh"
sha256sum "$original" "$here/00-probe.rs"
cp "$original" "$here/00-build.sh"
src="$tree/crates/cuda/src/qwen4_runner.rs"
test ! -e "$src.31"
cp "$src" "$src.31"
trap 'mv "$src.31" "$src"; touch "$src"' EXIT
python3 - "$src" "$variant" <<'PY'
import sys
from pathlib import Path
p=Path(sys.argv[1])
s=p.read_text()
k=sys.argv[2]
if k in ("hc","both","wide"):
    # A control for two sequences by eight positions. Larger grouped shapes are a separate test.
    assert s.count("spec_verify && !batched")==3
    limit=64 if k=="wide" else 16
    s=s.replace("spec_verify && !batched",f"(spec_verify || batched) && m <= {limit}")
if k=="wide":
    clause="let mxfp8_sc = if m > 16 {"
    assert s.count(clause)==3
    s=s.replace(clause,"let mxfp8_sc = if m > 16 && (!batched || m > 64) {",1)
    head="let mxfp8_sc = Some((self.scratch.mxfp8_xq.ptr(), self.scratch.mxfp8_xs.ptr()));"
    assert s.count(head)==1
    s=s.replace(head,head.replace("Some(","(m > 64).then_some("))
if k in ("f32","both","wide"):
    import re
    s,n=re.subn(r'(?:self\.)?n_slots > 1 \|\| env_flag\("Q4_SSM_BF16"\)',r'env_flag("Q4_SSM_BF16")',s)
    assert n==4
p.write_text(s)
PY
sha256sum "$src.31" "$src" "$tree"/crates/cuda/cu/{qwen4_qsa,qwen4_gdn,qwen4_hc_ple}.cu
bash "$here/00-build.sh" "$tree" "$variant"
