#!/usr/bin/env python3
"""Select existing kernels only. Both source files are copies in a disposable test tree."""
from pathlib import Path
import hashlib,sys
root,d,mode=Path(sys.argv[1]),Path(sys.argv[2]),sys.argv[3]
assert (root/".probe-root").exists() and mode in ("stock","dense","expert","both")
p=root/"crates/cuda/src/qsc_cuda.rs"
cli=root/"crates/cli/src/bin/perf_flint.rs"
def once(text,old,new):
    assert text.count(old)==1,old
    return text.replace(old,new)
s=Path(str(p)+".17policy").read_text()
if mode in ("dense","both"):
    # Leave scalar routers and other tensor types on their original branch.
    s=once(s,"if self.try_launch_hmma_prefill(", "if !matches!(self.canonical, Canonical::Nvfp4) && self.try_launch_hmma_prefill(")
if mode in ("expert","both"):
    s=once(s,"let use_hmma = x_bf16_ptr != 0 && kernels.sm.has_imma_s8();","let use_hmma = false;")
c=Path(str(cli)+".17policy").read_text()
i=c.index("    if do_prefill_parity {")
j=c.index("    if do_prefix_test {",i)
body=once((d/"05-align.rs").read_text(),"&[0,prompt_len,prompt_len/2,prompt_len-1,1,0]",
          "&[0,2,4,8,9,16,64,prompt_len,0]")
for path,b in [(p,s),(cli,c[:i]+body+c[j:])]:
    path.write_text(b)
    print("GENERATED",mode,path.name,hashlib.sha256(path.read_bytes()).hexdigest())
