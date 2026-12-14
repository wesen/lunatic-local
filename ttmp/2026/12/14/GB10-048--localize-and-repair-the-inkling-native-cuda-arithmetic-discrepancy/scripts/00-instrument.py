#!/usr/bin/env python3
"""Add synchronous snapshots only to the disposable perf_inkling tree."""
from pathlib import Path
import json,sys
root=Path(__file__).resolve().parent
s45=next(root.parents[1].glob("GB10-045--*"))/"scripts"
q=json.loads((s45/"00-fixed.json").read_text())["math"]
p=q["prompt"]
y=q["external"][:q["wrong"][0]]
assert (len(p),len(y))==(44,4)
cli=Path("crates/cli/src/bin/perf_inkling.rs")
runner=Path("crates/cuda/src/runner.rs")
runtime=Path("crates/cuda/src/runtime.rs")
def before(s,needle,src,n=1):
    assert s.count(needle)==n,(needle,s.count(needle))
    return s.replace(needle,src+"\n"+needle,1)
s=cli.read_text()
flags=(s45/"01-build.sh").read_text().split('block="""')[1].split('"""')[0]
s=before(s,"    let mut runner = cuda::CudaEngine::open_auto(",flags)
s=before(s,"    if let Some(pf) = ppl_path {","""
    if verify_parity {
        let p: &[u32]=&PROMPT;
        let tail: &[u32]=&TAIL;
        runner.reset()?;
        println!("ARM {mask} {:?}",runner.opts());
        let pred=runner.prefill(p,false)?;
        println!("PROMPT {} {pred}",p.len());
        for (j,&id) in tail.iter().enumerate(){
            let (pred,z)=runner.step_logits(id,p.len()+j)?;
            println!("NEXT {j} {pred} {} {}",z[171960],z[159306]);
        }
        return Ok(());
    }""".replace("&PROMPT","&"+str(p)).replace("&TAIL","&"+str(y)),2)
cli.write_text(s)
with runtime.open("a") as f:
    f.write("""
pub(crate) fn gb48_read(ptr:u64,len:usize)->Result<Vec<u8>> {
    let mut dst=vec![0u8;len];
    check(unsafe {sys::cuMemcpyDtoH_v2(dst.as_mut_ptr() as *mut c_void,ptr,len)}, "cuMemcpyDtoH_v2")?;
    Ok(dst)
}
""")
s=runner.read_text()
s=before(s,"        let lw: &DevLayerWeights = &self.weights.layers[layer_id];",r"""
        let gb48=|name:&str,addr:u64,row_bytes:usize| -> Result<()> {
            self.stream.synchronize()?;
            let bytes=crate::runtime::gb48_read(addr,n_rows*row_bytes)?;
            let path=format!("v{visit:02}-{start_pos:02}-{n_rows:02}-{name}");
            std::fs::write(path,bytes)?;
            Ok(())
        };
        gb48("input",in_partial_ptr,2*h)?;""")
s=before(s,"        if same_qkv_src {\n            if save_verify_conv {","""
        gb48("xq",self.scratch.d_q_src.ptr(),2*h)?;
        gb48("xk",k_src_ptr,2*h)?;
        gb48("xv",v_src_ptr,2*h)?;""")
s=before(s,"        let is_boundary = layer_id.is_multiple_of(t_cfg.n_layers_per_attn_res_block);","""
        gb48("q",self.scratch.d_q_clip.ptr(),2*q_dim)?;
        gb48("r",self.scratch.d_r_clip.ptr(),2*t_cfg.d_rel*t_cfg.num_attention_heads)?;
        gb48("gate",self.scratch.d_gate_raw.ptr(),2*q_dim)?;
        gb48("sink",self.scratch.d_sink_raw.ptr(),2*t_cfg.num_attention_heads)?;
        gb48("y",self.scratch.d_gqa_out.ptr(),2*q_dim)?;""")
s=before(s,"        let total_pairs = n_rows * t_cfg.num_experts_per_tok;","""
        gb48("att",self.scratch.d_attn_out.ptr(),2*h)?;
        gb48("mlp",self.scratch.d_mlp_normed.ptr(),2*h)?;""")
s=before(s,"        // Fork side-stream L2 prefetch RIGHT AFTER","""
        gb48("ids",self.scratch.d_rtr_ids.ptr(),4*t_cfg.num_experts_per_tok)?;
        gb48("g",self.scratch.d_rtr_wts.ptr(),4*t_cfg.num_experts_per_tok)?;
        gb48("part",self.scratch.d_part.ptr(),4*h*t_cfg.num_experts_per_tok)?;""")
s=before(s,"        Ok(())\n    }\n}\n\nfn xorshift_f64", '        gb48("out",out_partial_ptr,2*h)?;')
runner.write_text(s)
