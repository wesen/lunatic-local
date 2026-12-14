#!/usr/bin/env python3
"""Instrument a disposable native checkout. Run through 05-probe.sh."""
from pathlib import Path
import sys

root = Path.cwd()
assert (root / ".probe-root").is_file()
out = Path(sys.argv[1]).resolve()
out.mkdir()
runner = root / "crates/cuda/src/runner.rs"
df = root / "crates/cuda/src/qwen4_dflash2.rs"
ids = [200002, 200004, 34182, 279, 154554, 150628, 25, 220, 15, 200010, 200000, 200004,
       100887, 150202, 199489, 220, 16, 13, 18, 220, 137233, 82, 151777, 220, 16, 12, 146012,
       51, 150452, 155151, 149881, 150396, 150921, 187740, 150664, 13, 200010, 200001, 200008,
       40695, 152721, 13, 200010, 200001, 200004]
s = df.read_text()
s += r'''
pub(crate) static TRACE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

pub(crate) fn dump(stream: &Stream, name:&str, b:&DeviceBuffer, n:usize) -> Result<()> {
    if !TRACE.load(std::sync::atomic::Ordering::Relaxed) {return Ok(());}
    stream.synchronize()?;
    let mut bytes=vec![0;n.min(b.len())];
    b.read(0,&mut bytes)?;
    std::fs::write(format!("@OUT@/{}.bin",name),bytes)?;
    Ok(())
}
'''
for op, what in [
    ("// 2. Sliding-window GQA", ["res"]),
    ("// Attention dynamic conv prepare", ["norm"]),
    ("// Q + KV projections", ["conv","dyn"]),
    ("// Q/K norm + RoPE", ["q","kv_raw"]),
    ("// o_proj ->", ["attn_out","k_noise","v_noise"]),
    ("// MLP dynamic conv prepare", ["res","norm"]),
    ("// MLP gate_up", ["conv","dyn"]),
    ("// MLP conv finish", ["sub_out","mlp_w13","mlp_mid"]),
    ('unsafe { kernels.launch("q4_df2_conv_op", &lcfg_c, &mut mcf)? };', ["res","norm"]),
]:
    assert s.count(op) == 1, op
    stage = {"// 2. Sliding-window GQA":"embed", "// Attention dynamic conv prepare":"input",
             "// Q + KV projections":"attconv", "// Q/K norm + RoPE":"proj",
             "// o_proj ->":"att", "// MLP dynamic conv prepare":"postatt",
             "// MLP gate_up":"mlpconv", "// MLP conv finish":"mlp"}.get(op, "postmlp")
    idx = "0" if stage=="embed" else "l"
    inject = "".join('if TRACE.load(std::sync::atomic::Ordering::Relaxed) { dump(stream,&format!("{}_'+stage+'_'+w+'",'+idx+'), &self.block_'+w+',usize::MAX)?; }\n' for w in what)
    s=s.replace(op,op+"\n"+inject if stage=="postmlp" else inject+op)
df.write_text(s.replace("@OUT@",str(out)))
t = r'''
#[test]
fn gb10_trace_draft() -> Result<()> {
    use crate::qwen4_dflash2::{TRACE,dump};
    let ids = @IDS@;
    let mut opts = CudaOpts::fast(true);
    opts.fp8_mtp = @FP8@;
    let mut r = InklingCuda::open_on_device_with_slots(
        Path::new("/home/manuel/data/inkling/models/Inkling-2-Mini"),
        Some(Path::new("@DRAFT@")), Device::get(0)?,32768,4096,opts,1)?;
    r.reset()?;
    let anchor=r.prefill(&ids,true)?;
    let hdr=[r.slot.pos as i32, r.slot.mtp_len as i32,anchor as i32];
    println!("before draft {hdr:?}");
    r.slot.d_round_io.write_async(0,bytemuck::cast_slice(&hdr),&r.stream)?;
    TRACE.store(true,std::sync::atomic::Ordering::Relaxed);
    r.propose_only_device_body()?;
    dump(&r.stream,"io",&r.slot.d_round_io,1024)?;
    if let Some(InklingDraft::DFlash2 {model:m,packed_taps})=&r.mtp {
        dump(&r.stream,"taps",packed_taps,ids.len()*4*2304*2)?;
        dump(&r.stream,"ctx",&m.ctx_hidden,ids.len()*2304*2)?;
        for (l,(k,v)) in m.k_rings.iter().zip(&m.v_rings).enumerate() {
            dump(&r.stream,&format!("{}_kctx",l),k,ids.len()*8*128*2)?;
            dump(&r.stream,&format!("{}_vctx",l),v,ids.len()*8*128*2)?;
        }
        dump(&r.stream,"top_vals",&m.top_vals,7*16*4)?;
        dump(&r.stream,"top_ids",&m.top_ids,7*16*4)?;
        dump(&r.stream,"sel_h",&m.sel_h_out,7*256*2)?;
        dump(&r.stream,"logits",&m.logits_f32,7*201024*4)?;
    }
    TRACE.store(false,std::sync::atomic::Ordering::Relaxed);
    let mut actual=vec![anchor];
    for _ in 0..7 {actual.push(r.step_m1(*actual.last().unwrap(),r.pos())?);}
    println!("plain {actual:?}");
    Ok(())
}
'''
runner.write_text(runner.read_text()+t.replace("@IDS@",str(ids)).replace("@DRAFT@",str(root.parent/"df2")).replace("@FP8@",sys.argv[2]))
