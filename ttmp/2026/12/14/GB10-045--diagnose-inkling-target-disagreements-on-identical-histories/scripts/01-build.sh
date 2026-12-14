#!/bin/bash
# Instrument only perf_inkling in the disposable tree. Engine code stays untouched.
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
src=crates/cli/src/bin/perf_inkling.rs
test ! -e "$src.45"
cp "$src" "$src.45"
trap 'mv "$src.45" "$src"; touch "$src"' EXIT
sha256sum "$src" crates/cuda/src/{runner,engine,weights}.rs "$here"/{00-ids.rs,01-forced.rs}
python3 - "$src" "$here" <<'PY'
from pathlib import Path
import sys
p,d=map(Path,sys.argv[1:])
s=p.read_text()
a="    let mut runner = cuda::CudaEngine::open_auto("
b="    if let Some(pf) = ppl_path {"
assert s.count(a)==1 and s.count(b)==2
block="""
    let argv: Vec<_>=std::env::args().collect();
    let mask: u32=argv[argv.iter().position(|x| x=="--factors").unwrap()+1].parse()?;
    assert!(mask<=15);
    opts.fp8_dense_in=mask&1!=0;
    opts.mxfp8_wo=mask&2!=0;
    opts.fp8_unembed=mask&4!=0;
    opts.kv_fp8=mask&8!=0;
    opts.fp8_prefill_attn_auto=opts.kv_fp8;
"""
raw=(d/"01-forced.rs").read_text().replace("FIXED_ROWS",(d/"00-ids.rs").read_text().strip())
s=s.replace(a,block+a,1)
p.write_text(s.replace(b,raw+"\n"+b,1))
PY
sha256sum "$src"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build --locked -p lunatic-local --no-default-features --features cuda --bin perf_inkling
sha256sum target/debug/perf_inkling
date -u
