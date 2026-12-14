#!/usr/bin/env python3
"""Generate a controlled microbenchmark in an isolated checkout from the normal CLI."""
import json,sys
from pathlib import Path

root=Path.cwd()
assert (root/".probe-root").exists()
here=Path(__file__).resolve().parent
runner=root/"crates/cuda/src/runner.rs"
bench=root/"crates/cli/src/bin/perf_inkling.rs"
labels=here/"../../GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts/03-prompts.txt"
prompts=json.loads(labels.read_text().removeprefix("PROMPTS "))
assert sys.argv[1] in ("normal","eight","plain")
if sys.argv[1]=="eight":
    r=runner.read_text()
    before="let mut sfx_patch_from: Option<usize> = pld_from"
    assert r.count(before)==1
    r=r.replace(before,"w = rem_toks.min(8);\n                w_idx = w-1;\n                "+before)
    assert r.count('let use_w16 = !env_flag("INK_NO_W16");')==1
    runner.write_text(r.replace('let use_w16 = !env_flag("INK_NO_W16");','let use_w16 = false;'))
b=bench.read_text()
anchor="    let t0 = std::time::Instant::now();\n    let want_mtp ="
assert b.count(anchor)==1
test=r'''    if let Some(draft)=draft_path {
        let opts=cuda::CudaOpts::fast(@DRAFT@);
        let mut r=cuda::InklingCuda::open_on_device_with_slots(
            model_path,Some(draft),cuda::runtime::Device::get(0)?,32768,3072,opts,1)?;
        let cases=[
@CASES@
        ];
        let warm=serve::Engine::render_chat_inkling_effort(None,
            &[("user".into(),"Explain why fresh snow looks white.".into())],Some("low"));
        let _=r.generate_stream(&tok.encode(&warm)?,160,None,&mut |_|true)?;
        for rep in 0..3 {
            for (label,prompt) in cases {
                // Reverse the two treatments on alternating repeats and report each.
                for k in 0..2 {
                    let generated_open=(k+rep)%2==0;
                    let s=serve::Engine::render_chat_inkling_effort(None,&[("user".into(),prompt.into())],Some("low"));
                    let input=if generated_open {s.strip_suffix("<|message_model|><|content_thinking|>").unwrap()} else {&s};
                    let ids=tok.encode(input)?;
                    let policy=if generated_open {"hf"} else {"native"};
                    r.reset()?;
                    let mut ticks=Vec::with_capacity(160);
                    let t=std::time::Instant::now();
                    let (out,stats)=r.generate_stream(&ids,160,None,&mut |_|{ticks.push(t.elapsed().as_nanos());true})?;
                    assert_eq!(out.len(),160);
                    println!("BORDER {label} {policy} {rep} {} {} {} {:.6} {:.6} {ticks:?}",stats.rounds,stats.drafted,stats.accepted,stats.verify_secs,stats.prefill_secs);
                    if rep==0 {
                        println!("PROMPT {label} {policy} {ids:?}");
                        println!("TEXT {label} {policy} {:?}",tok.decode(&out)?);
                    }
                    println!("OUTPUT {label} {policy} {rep} {out:?}");
                }
            }
        }
        return Ok(());
    }
'''
test=test.replace("@CASES@","\n".join("("+json.dumps(a)+","+json.dumps(b)+")," for a,b in prompts))
bench.write_text(b.replace(anchor,test.replace("@DRAFT@",str(sys.argv[1]!="plain").lower())+anchor))
