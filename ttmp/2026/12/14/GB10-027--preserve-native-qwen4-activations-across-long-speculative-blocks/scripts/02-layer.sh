#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
date -u
cd "$1"
test -f .probe-root
p=crates/cuda/src/qwen4_runner.rs
sha256sum "$p" "$here"/02-{layer.rs,ids.txt}
test ! -e "$p.27"
cp "$p" "$p.27"
trap 'mv "$p.27" "$p"; touch "$p"' EXIT
python3 - "$p" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=p.read_text()
k='if force_dense_qsa { 4 } else { 8 }'
assert s.count(k)==1
s=s.replace(k,'if force_dense_qsa || start_pos==11000 { 4 } else { 8 }')
for after,layer,name,n,point in [
    ('self.launch_hc_mix(&lw.attn_hc,','l','mixed_bf16','h','mixer_in'),
    ('self.kernels.launch("q4_qsa_prep_append",','l','qsa_q','nh * hd','query'),
    ('self.kernels.launch("q4_qsa_splitk_reduce",','l','qsa_attn_out','nh * hd','attention'),
    ('self.launch_hc_mix(&lw.mlp_hc,','l','mixed_bf16','h','mlp_in'),
    ('self.launch_hc_mix(&self.weights.head_hc,','40','mixed_bf16','h','final')]:
    assert s.count(after)==1
    i=s.index('\n',s.index(after))
    s=s[:i]+f'\n            if start_pos>=10000 {{ trace_gb27(&self.stream,{layer},&self.scratch.{name},{n},"{point}",!spec_verify)?; }}'+s[i:]
p.write_text(s)
PY
cat "$here"/02-layer.rs >> "$p"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --lib gb27_layer -- --nocapture --test-threads=1
date -u
