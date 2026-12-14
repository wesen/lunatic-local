#!/usr/bin/env python3
"""GB10-041. Sweep only the 4 vs 8 branch. The graph and the target sampler are unchanged."""
from pathlib import Path
import hashlib
import re
import sys

tree=Path(sys.argv[1])
assert (tree/".probe-root").read_text().strip()=="c5279e1aa0292e0234644699ab6021a340845a64"
df=tree/"crates/cuda/src/qwen4_dflash2.rs"
r=tree/"crates/cuda/src/qwen4_runner.rs"

def once(s, old, new):
    assert s.count(old)==1,old
    return s.replace(old,new)

s=df.read_text()
s=once(s, """        d_verify_toks: u64,
    ) -> Result<()> {
        self.propose_block8_batch_async""", """        d_verify_toks: u64,
        confidences: u64,
    ) -> Result<()> {
        self.propose_block8_batch_async""")
s=once(s, "0, d_verify_toks, 0, None, None)", "0, d_verify_toks, confidences, None, None)")
p=r.read_text()
p=once(p, "    verify_toks_host: HostMappedBuffer, //",
       "    draft_confidence: HostMappedBuffer, // Seven conditional top-16 probabilities.\n    verify_toks_host: HostMappedBuffer, //")
p=once(p, "            verify_toks_host: HostMappedBuffer::",
       "            draft_confidence: HostMappedBuffer::alloc_zeroed(&ctx, 7 * size_of::<f32>())?,\n            verify_toks_host: HostMappedBuffer::")
pat=r"(df2\.propose_block8_async\([^;]+?\n)( +)(self\.scratch\.verify_toks_host\.ptr\(\),\n)"
p,n=re.subn(pat, r"\1\2\3\2self.draft_confidence_ptr(),\n",p)
assert n==2
p=once(p,"    fn launch_df2_round(", """    fn draft_confidence_ptr(&self) -> u64 {
        if self.sm == Sm::Sm121a && self.n_slots == 1 && self.tp_ep.is_none() {
            self.scratch.draft_confidence.ptr()
        } else {
            0
        }
    }

    fn launch_df2_round(""")
p=once(p,"                let w = if ext_w >= 16 {","""                // The stream is synchronized. P(prefix >= j) is the product of
                // conditional draft probabilities through j. Positions four
                // through seven are the extra progress available at width 8.
                let small = if single_spark && ext_w < 12 {
                    let ps: &[f32] = bytemuck::cast_slice(self.scratch.draft_confidence.host_slice());
                    let (mut survival, mut extra) = (1.0f32, 0.0f32);
                    for (i, &prob) in ps[..7].iter().enumerate() {
                        survival *= prob;
                        if i >= 3 {
                            extra += survival;
                        }
                    }
                    extra < 1.6287029
                } else {
                    ema_acc < 2.15
                };
                let w = if ext_w >= 16 {""")
p=once(p, "} else if ema_acc < 2.15 {","} else if small {")
for path,body in ((r,p),(df,s)):
    print("PATCH",path.name,hashlib.sha256(body.encode()).hexdigest())
    path.write_text(body)
