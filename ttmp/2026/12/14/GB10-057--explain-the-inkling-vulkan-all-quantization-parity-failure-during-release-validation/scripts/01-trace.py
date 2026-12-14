"""Compare every pair of synthetic tokens after a common sequential prefix."""
from pathlib import Path
t=Path("crates/model/tests/all_models_23_quants.rs")
s=t.read_text()
where='        "Inkling ALL-23: cos(eval,cpu)='
i=s.rindex('    eprintln!(',0,s.index(where))
s=s[:i]+'''    eprintln!("{}", gpu.info().lines().take(3).collect::<Vec<_>>().join("\\n"));
    eng.reset_state(&gpu)?;
    let mut reference = Vec::new();
    let mut state = model::inkling::InklingCpuState::new(&cfg);
    for (pos,&tok) in prompt.iter().enumerate() {
        let expected = model::inkling::forward_token_cpu(&g,&cfg,&mut state,tok,pos)?;
        let (chosen,_) = eng.step(&gpu,&g,tok,pos as u32)?;
        let values = eng.read_softcapped_logits(&gpu)?;
        eprintln!("ROW {} cpu={} seq={} seq_logits={} cos={:.9}",pos,argmax(&expected),chosen,argmax(&values),cosine(&values,&expected));
        reference.push(values);
    }
    for start in 0..prompt.len()-1 {
        eng.reset_state(&gpu)?;
        for (pos,&tok) in prompt[..start].iter().enumerate() {
            let _=eng.step(&gpu,&g,tok,pos as u32)?;
        }
        let (chosen,_) = eng.step_batch(&gpu,&prompt[start..start+2],start as u32)?;
        for slot in 0..2 {
            let values=eng.read_softcapped_logits_slot(&gpu,slot)?;
            let refrow=&reference[start+slot];
            eprintln!("PAIR {} slot={} seq={} pair={} read={} cos_seq={:.9} cos_first={:.9}",start,slot,
                argmax(refrow),chosen[slot],argmax(&values),cosine(&values,refrow),cosine(&values,&reference[start]));
        }
    }
''' +s[i:]
t.write_text(s)
