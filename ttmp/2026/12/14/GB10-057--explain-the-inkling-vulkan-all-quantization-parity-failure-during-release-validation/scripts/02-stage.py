"""Compare the first causal row on the same command schedules, layer by layer.
Group submissions end at initialized activation boundaries. No CPU oracle required."""
from pathlib import Path
import sys
src=Path("crates/model/src/inkling_gpu.rs")
s=src.read_text()
def replace(a,b):
    global s
    assert s.count(a)==1,(a,s.count(a))
    s=s.replace(a,b)
replace("    steps: Vec<InkStep>,","    marks: [Vec<(usize,usize,usize,String)>;2],\n    steps: Vec<InkStep>,")
replace("        let build_schedule = |m:",'''        let mut marks: [Vec<(usize,usize,usize,String)>;2] = [Vec::new(),Vec::new()];
        let mut build_schedule = |m:''')
replace("            steps_batch,\n","            marks,\n            steps_batch,\n")
def mark(before,rows):
    code=""
    for buf,width in rows:
        if "--coarse" in sys.argv[1:] and buf in ("i_kc","i_vc","i_gate"):
            continue
        when=" && visit==0" if buf in ("i_kc","i_vc") else ""
        code+=f'''                if m<=2 && !multi_seq{when} {{marks[m as usize-1].push((steps.len(),{buf},{width},format!("{{visit}}/{{ip}}/{buf}")));}}\n'''
    replace(before,code+before)
mark("                // E. All attention input", [("i_q8_0","e/4"),("i_sa_0","e/32")])
mark("                // F+G. Fused K/V conv",[("i_q","nh*hd"),("i_k_raw","nkv*hd"),("i_v_raw","nkv*hd"),("i_r","nh*n_rel"),("i_sinks","nh"),("i_gate","nh*hd")])
mark("                let p_att = push_pipe(",[("i_q","nh*hd"),("i_r","nh*n_rel"),("i_kc","nkv*hd/2"),("i_vc","nkv*hd/2")])
mark("                // H. wo ->",[("i_q8_attn","nh*hd/4"),("i_sa_attn","nh*hd/32")])
mark("                // I. FFN depth mix",[("i_wo_out","e"),("i_ffn_inp","e")])
mark("                // J. Router matvec",[("i_q8_0","e/4"),("i_sa_0","e/32")])
mark("                // K. Experts:",[("i_router","n_exp"),("i_exp_ids","k_exp"),("i_exp_w","k_exp")])
mark("                // Fused sum8_experts + ffn_post_conv",[("i_gu_out","2*n_ff*k_exp"),("i_q8_mid","k_exp*n_ff/4"),("i_dn_out","k_exp*e")])
mark("            }\n\n            // Capture final DSpark target tap",[("i_cur","e")])
replace("    pub fn num_steps(&self)",(Path(__file__).parent/"02-stage.rs").read_text()+"\n    pub fn num_steps(&self)")
src.write_text(s)
test=Path("crates/model/tests/all_models_23_quants.rs")
s=test.read_text()
replace("    let prompt = [3u32, 7, 11, 5, 19, 2];\n    // 1. Prefill + logits",'''    let prompt = [3u32, 7, 11, 5, 19, 2];
    if prompt[0] == 3 {
        let single = eng.stages(&gpu,&prompt[..1])?;
        let double = eng.stages(&gpu,&prompt[..2])?;
        assert_eq!(single.len(),double.len());
        for ((a,x),(b,y)) in single.iter().zip(double.iter()) {
            assert_eq!(a,b);
            assert_eq!(x.len(),y.len());
            let n=x.iter().zip(y).filter(|(v,w)|v!=w).count();
            if let Some(i)=x.iter().zip(y).position(|(v,w)|v!=w) {
                eprintln!("DIFF {a} {n}/{} first={i} bits={:08x}/{:08x} f32={}/{}",x.len(),x[i],y[i],f32::from_bits(x[i]),f32::from_bits(y[i]));
            } else {eprintln!("SAME {a} {}",x.len());}
        }
        return Ok(());
    }
    // 1. Prefill + logits''')
test.write_text(s)
