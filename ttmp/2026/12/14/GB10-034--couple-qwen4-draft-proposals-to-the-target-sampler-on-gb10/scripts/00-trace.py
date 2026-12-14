#!/usr/bin/env python3
"""Instrument only the single-sequence Qwen4 client in an isolated, non-shipping tree."""
from pathlib import Path
import sys
p = Path(sys.argv[1])
assert (p/".probe-root").is_file()
src = p/"crates/cuda/src"
r, d, c = src/"qwen4_runner.rs", src/"qwen4_dflash2.rs", src.parent/"cu/qwen4_dflash2.cu"

def once(s, old, new):
    assert s.count(old) == 1, (old, s.count(old))
    return s.replace(old, new)

# These 224 extra float slots are independent of the 32 proposal entries.
# All single-slot calls into propose_block8_async run with this enlarged host allocation.
a = once(d.read_text(), "d_anchor, 0, d_verify_toks, 0, None, None)",
         "d_anchor, 0, d_verify_toks, d_verify_toks + 32 * 4, None, None)")
b = c.read_text()
i = b.index("            if (a.confidences) {")
j = b.index("            int chosen", i)
b = b[:i]+b[j:]
# One writer per candidate. The floats can represent every vocabulary ID exactly.
b = once(b, "s_scores[k] = score;", """s_scores[k] = score;
                    if (a.confidences) {
                        a.confidences[step * 32 + k] = score;
                        a.confidences[step * 32 + 16 + k] = (float)cand;
                    }""")
s = r.read_text()
s = once(s, "verify_toks_host: HostMappedBuffer::alloc_zeroed(&ctx, max_spec_m * 4)?",
         "verify_toks_host: HostMappedBuffer::alloc_zeroed(&ctx, max_spec_m.max(256) * 4)?")
s = once(s, "            let mut ema_acc = 3.5f32;", """            let mut trace = Vec::<u32>::new();
            let write_trace = |data: &[u32]| -> Result<()> {
                use std::io::Write;
                std::fs::OpenOptions::new().append(true).create(true).open("trace.bin")?
                    .write_all(bytemuck::cast_slice(data))?;
                Ok(())
            };
            let mut ema_acc = 3.5f32;""")
s = once(s, "                let (w, short_ctx) = verify_span(self.slots[0].pos, w,", """                // Q4_NO_W16=1 disables extensions. Request width eight even at low acceptance.
                let (w, short_ctx) = verify_span(self.slots[0].pos, w.max(8),""")
s = once(s,"                self.run_df2_round(w, short_ctx, head)?;", """                assert!(!allow_w16 && !periodic && w <= 8);
                let mut rec=[0u32;256];
                rec[0]=emitted as u32;
                rec[1]=w as u32;
                rec[3]=self.slots[0].pos as u32;
                rec[5]=short_ctx as u32;
                rec[8..16].copy_from_slice(&block[..8]);
                rec[24]=max_new as u32;
                rec[25]=prompt.len() as u32;
                if let Some((_,seed))=sampling {
                    rec[26]=seed as u32;
                    rec[27]=(seed >> 32) as u32;
                }
                let view:&[u32]=bytemuck::cast_slice(self.scratch.verify_toks_host.host_slice());
                rec[32..].copy_from_slice(&view[32..256]);
                let trace_start=std::time::Instant::now();
                self.run_df2_round(w, short_ctx, head)?;""")
s = once(s, "                self.suffix.push_tokens(&out_toks[..produced]);", """                rec[2]=produced as u32;
                rec[4]=trace_start.elapsed().as_nanos().min(u32::MAX as u128) as u32;
                rec[16..24].copy_from_slice(&out_toks[..8]);
                trace.extend_from_slice(&rec);
                self.suffix.push_tokens(&out_toks[..produced]);""")
key = "stats.verify_secs = t_dec.elapsed().as_secs_f64();"
assert s.count(key)==2
s = s.replace(key, key+"\n                        write_trace(&trace)?;")
r.write_text(s)
d.write_text(a)
c.write_text(b)
