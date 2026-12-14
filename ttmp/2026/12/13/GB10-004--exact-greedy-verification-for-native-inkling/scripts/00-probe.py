#!/usr/bin/env python3
"""Instrument an isolated checkout. Never run against the primary worktree."""
from pathlib import Path
import sys
base = Path(sys.argv[1])
assert base.name == "probe" and (base / ".probe-root").exists()
mode = sys.argv[2]
assert mode in ("control", "attention", "attention_dense", "dense", "source", "simt")
src = base/"crates/cuda/src/runner.rs"
s = src.read_text()
def replace(a, b):
    global s
    assert s.count(a) == 1, (a, s.count(a))
    s = s.replace(a,b)
def before(needle, stage, ptr, length, visit="visit"):
    replace(needle, f'        self.probe_capture({visit}, "{stage}", {ptr}, {length})?;\n' + needle)
if mode.startswith("attention"):
    replace("&& n_rows == 1 && !is_local && (use_pos_ptr", "&& false && n_rows == 1 && !is_local && (use_pos_ptr")
if mode == "simt":
    replace("&& n_rows == 1 && !is_local && (use_pos_ptr", "&& (n_rows == 1 || save_verify_conv) && !is_local && (use_pos_ptr")
    replace('"ink2_gqa_decode_g3_splitk", [1,', '"ink2_gqa_decode_g3_splitk", [n_rows as u32,')
    replace('"ink2_gqa_splitk_reduce", [1, t_cfg.num_attention_heads', '"ink2_gqa_splitk_reduce", [n_rows as u32, t_cfg.num_attention_heads')
if "dense" in mode:
    # Request the row-invariant projection variant in the m=1 path.
    a, b = s.split("    fn run_layer_gpu(",1)
    s = a + "    fn run_layer_gpu(" + b.replace(".gemm_bf16_ex(", ".gemm_bf16_verify(")
before("        let k_src_ptr = if same_qkv_src", "norm", "self.scratch.d_q_src.ptr()", "h")
before("        let fuse_combine_sconv =", "q", "self.scratch.d_qpack_tmp.ptr()", "q_dim")
before("        let is_boundary = layer_id.is_multiple_of(", "attn", "self.scratch.d_gqa_out.ptr()", "q_dim")
before("        if let Some(ep) = &self.tp_ep {\n            ep.launch_allreduce_bf16(\n                &self.kernels,\n                &self.stream,\n                (2 * visit) as i32,", "wo", "wo_dst", "h")
before("        let is_repacked_moe = match", "mlp", "self.scratch.d_mlp_normed.ptr()", "h")
before("        Ok(())\n    }\n}\n\nfn xorshift_f64", "partial", "out_partial_ptr", "h")
before("                if let Some(out_tok_ptr) = greedy_argmax_out_ptr", "final", "unembed_in", "h", "num_visits")
s += r'''
static PROBE: std::sync::atomic::AtomicBool = std::sync::atomic::AtomicBool::new(false);

impl InklingCuda {
    fn probe_capture(&self, visit: usize, name: &str, ptr: u64, len: usize) -> Result<()> {
        use std::io::Write;
        if PROBE.load(std::sync::atomic::Ordering::Relaxed) {
            let buf = DeviceBuffer::alloc(&self.ctx, len*2)?;
            crate::runtime::copy_dtod_async(buf.ptr(), ptr, len*2, &self.stream)?;
            self.stream.synchronize()?;
            let mut bytes = vec![0;len*2];
            buf.read(0, &mut bytes)?;
            let mut f = std::fs::OpenOptions::new().create(true).append(true).open("rows.dat")?;
            writeln!(&mut f,"{visit} {name} {len}")?;
            f.write_all(&bytes)?;
        }
        Ok(())
    }
    pub fn probe_greedy(&mut self, ids:&[u32]) -> Result<()> {
        println!("Prompt IDs {ids:?}");
        for width in [0, 1, 2, 4, 8, 10, 11, 16] {
            self.reset()?;
            let anchor = self.prefill(ids, width > 0)?;
            let mut header = vec![self.slot.pos as u32, self.slot.mtp_len as u32];
            header.resize(2 + width.max(1), anchor);
            self.slot.d_round_io.write_async(0, bytemuck::cast_slice(&header), &self.stream)?;
            self.scratch.d_tokens.write_async(0, &anchor.to_le_bytes(), &self.stream)?;
            self.stream.synchronize()?;
            PROBE.store(true, std::sync::atomic::Ordering::Relaxed);
            if width == 0 {
                self.decode_m1_device_body()?;
            } else {
                self.verify_bs_device_body(width, MAX_SPEC_WIDTH)?;
            }
            PROBE.store(false, std::sync::atomic::Ordering::Relaxed);
            self.stream.synchronize()?;
            let mut bytes = [0;4];
            if width == 0 {
                self.scratch.d_argmax_ids.read(0,&mut bytes)?;
            } else {
                self.slot.d_round_io.read(8+MAX_SPEC_WIDTH*4,&mut bytes)?;
            }
            println!("anchor={anchor} width={width} row0={}", u32::from_le_bytes(bytes));
            std::fs::rename("rows.dat",format!("rows-{width:02}.dat"))?;
        }
        Ok(())
    }
}
'''
src.write_text(s)
src = base/"crates/cli/src/bin/perf_inkling.rs"
s = src.read_text()
needle = "        let mut spec_outs = Vec::with_capacity(prompts.len());"
replace(needle, '''        if let cuda::CudaEngine::InklingTp1(ref mut r) = runner {
            let rendered = serve::Engine::render_chat_inkling(None, &[("user".into(), prompts[2].into())]);
            r.probe_greedy(&tok.encode(&rendered)?)?;
        }
''' + needle)
needle = "            let same = p_out == s_out;"
replace(needle, needle + '\n            println!("probe case={pi} plain={p_out:?} spec={s_out:?}");')
src.write_text(s)
