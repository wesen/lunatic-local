#!/usr/bin/env python3
"""Generate isolated code to read per-position proposals through the actual renderer and engine."""
from pathlib import Path
import json
import sys

root=Path.cwd()
assert (root/".probe-root").exists()
src=Path(__file__).resolve().parent
runner=root/"crates/cuda/src/runner.rs"
bench=root/"crates/cli/src/bin/perf_inkling.rs"
control=next(json.loads(l[8:]) for l in (src/"03-prompts.txt").read_text().splitlines() if l.startswith("PROMPTS "))
# Separate public measurement cases from three new prompts with the same three task categories.
# The CLI case uses its own 128-token length and template. Keep the public stream lengths.
cases=[(k,p,"low",160) for k,p in control]+[
("cli","Write a concise Python implementation of binary search and explain its time complexity step by step.","none",128),
("new-code","Implement a Go function that reads newline-separated integers, skips blank lines and returns the sum and any error. Include an example test and explain why it covers the tricky cases.","low",160),
("new-prose","Write a sustained dialogue in which a junior geologist and a photographer discuss an unexpected gap in a survey archive. Show their disagreement through specific details. Continue for several paragraphs.","low",160),
("new-math","Derive a formula for the first and second moments of the number of heads from n biased coin flips. State the independence assumption and show every step.","low",160)]
runner.write_text(runner.read_text()+r'''
impl InklingCuda {
    pub fn trace_gb7(&mut self, label:&str, ids:&[u32], n:usize)->Result<Vec<u32>> {
        self.reset()?;
        let mut token=self.prefill(ids,true)?;
        let mut truth=vec![token];
        println!("CASE {label} {n} {ids:?}");
        println!("COST {label} {:?}",self.slot.measured_round_ms);
        for j in 0..n-1 {
            assert_eq!(self.pos(),self.mtp_len());
            let hdr=[self.slot.pos as i32,self.slot.mtp_len as i32,token as i32];
            self.slot.d_round_io.write_async(0,bytemuck::cast_slice(&hdr),&self.stream)?;
            if let Some(exec)=self.slot.graph_propose.as_ref() {
                exec.launch(&self.stream)?;
            } else {
                self.propose_only_device_body()?;
            }
            self.stream.synchronize()?;
            let mut guesses=[0_u32;8];
            let mut confs=[0_f32;7];
            self.slot.d_round_io.read(8,bytemuck::cast_slice_mut(&mut guesses))?;
            self.slot.d_round_io.read(8+2*MAX_SPEC_WIDTH*4,bytemuck::cast_slice_mut(&mut confs))?;
            assert_eq!(guesses[0],token);
            let mut candidates=[0_u32;112];
            if let Some(InklingDraft::DFlash2{model,..})=&self.mtp {
                model.top_ids.read(0,bytemuck::cast_slice_mut(&mut candidates))?;
            }
            println!("TRACE {label} {j} {guesses:?} {confs:?} {candidates:?}");
            token=self.step_m1_taps(token)?;
            truth.push(token);
        }
        println!("TRUTH {label} {truth:?}");
        self.reset()?;
        let (check,stats)=self.generate_stream(ids,n,None,&mut |_|true)?;
        assert_eq!(truth,check);
        println!("CHECK {label} {} {} {} {:.6}",stats.rounds,stats.drafted,stats.accepted,stats.verify_secs);
        Ok(truth)
    }
}
''')
b=bench.read_text()
anchor="    let t0 = std::time::Instant::now();\n    let want_mtp ="
assert b.count(anchor)==1
test=r'''    if let Some(draft)=draft_path {
        let mut opts=cuda::CudaOpts::fast(true);
        opts.fp8_mtp=@FP8@;
        let mut r=cuda::InklingCuda::open_on_device_with_slots(
            model_path,Some(draft),cuda::runtime::Device::get(0)?,32768,3072,opts,1)?;
        for (name,prompt,effort,n) in [
@LIST@
        ] {
            let s=serve::Engine::render_chat_inkling_effort(None,&[("user".into(),prompt.into())],Some(effort));
            let ids=tok.encode(&s)?;
            let out=r.trace_gb7(name,&ids,n)?;
            println!("DECODED {name} {:?}",tok.decode(&out)?);
        }
        return Ok(());
    }
'''
assert sys.argv[1] in ("true","false")
bench.write_text(b.replace(anchor,test.replace("@FP8@",sys.argv[1]).replace("@LIST@","\n".join("("+",".join(json.dumps(x) for x in row)+")," for row in cases))+anchor))
