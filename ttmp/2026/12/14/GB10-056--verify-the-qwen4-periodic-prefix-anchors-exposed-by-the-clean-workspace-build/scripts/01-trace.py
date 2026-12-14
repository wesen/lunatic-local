"""Print only decisions and lengths from the observed engine. Use inside a clean local archive."""
from pathlib import Path
src=Path("crates/model/src/qwen4_gpu.rs")
s=src.read_text()
def insert_after(anchor,code):
    global s
    assert s.count(anchor)==1, anchor
    s=s.replace(anchor,anchor+"\n"+code)
insert_after("pub fn set_prefill_chunk_cap(&mut self, cap: Option<usize>) {",
    '        eprintln!("CAP requested={:?} coop_prefill={} anchors={} banks={}", cap, self.prefill.is_some(), self.prefix_slots.len(), self.attn_banks.len());')
insert_after("pub fn restore_prefix_or_reset(&mut self, gpu: &Gpu, prompt: &[u32], need_mtp: bool) -> Result<usize> {",
    '''        eprintln!("RESTORE len={} mtp={} saved(len,periodic,mtp,exact)={:?}", prompt.len(), need_mtp,
            self.prefix_slots.iter().filter(|s| !s.tokens.is_empty()).map(|s| (s.tokens.len(),s.is_periodic,s.has_mtp,s.exact_pred.is_some())).collect::<Vec<_>>());''')
if "struct PeriodicAnchors" in s:
    insert_after('let stride = (chunk_cap * 4).clamp(64, 8192);',
        '        eprintln!("CADENCE cap={} stride={} start={} tokens={}",chunk_cap,stride,start,tokens);')
else:
    insert_after('let periodic_stride = (chunk_cap * 4).clamp(64, 8192);',
        '        eprintln!("FAST cap={} stride={}",chunk_cap,periodic_stride);')
insert_after("ps.is_periodic = true;",'        eprintln!("SAVED periodic={} mtp={}", len, mtp_ok);')
insert_after("// Only zero i_mtp_h_in on cold start (pos0 == 0); restored prefixes already staged h_{pos0-1}!",
    '                eprintln!("MTP fallback position={} n={} batch={}", pos0,prompt.len(),m);')
src.write_text(s)
t=Path("crates/model/tests/qwen4_q4km.rs")
s=t.read_text()
where="    eng.set_prefill_chunk_cap(Some(16));"
assert where in s
t.write_text(s.replace(where,'    eprintln!("{}",gpu.info().lines().take(3).collect::<Vec<_>>().join("\\n"));\n'+where,1))
