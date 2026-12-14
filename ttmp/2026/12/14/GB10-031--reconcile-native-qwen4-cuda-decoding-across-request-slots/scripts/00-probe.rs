        if verify_parity {
            // Test the public worker API directly. Each FIXTURE remains independent of the slot.
            let prompts = [
                ("code", "Write a complete, well-structured Python LRU cache class with get, put, and 5 unit tests."),
                ("struct", "Generate a JSON array of 15 customer records with id, name, email, tier, and balance fields."),
                ("prose", "Write a thoughtful essay about how local AI inference changes personal computing."),
            ];
            let mut ids: Vec<Vec<u32>> = prompts.iter().map(|(_,p)| render(p, "off")).collect::<Result<_>>()?;
            if has("--long") {
                let budget = runner.cfg.indexer_budget;
                let mut prefix = tok.tokenize_segment(&"The north field contains twelve red tents. ".repeat(budget), false)?;
                prefix.truncate(budget + 1 - ids[1].len());
                ids[1].splice(..0, prefix);
            }
            for (idx,row) in ids.iter().enumerate() {
                println!("INPUT {} {:?}", prompts[idx].0,row);
            }
            println!("WORKER slots={} ctx={} chunk={} draft={}",runner.n_slots,runner.slot_ctx_cap(),runner.chunk,runner.has_draft());
            let config = cuda::CudaSampleCfg {
                temp: 0.6, top_k: 20, top_p: 0.95, min_p: 0.0, presence_penalty: 1.0,
            };
            let sample = |k: usize, n: usize| {
                let start: u64 = [37,7632647173703958409,u64::MAX][k];
                verify_sampled.then_some((config,start.wrapping_add((n as u64).wrapping_mul(0x9E37_79B9_7F4A_7C15))))
            };
            let ordinary = |r: &mut cuda::Qwen4Cuda, k: usize| -> Result<()> {
                r.reset()?;
                let mut out=Vec::new();
                let params=sample(k,0);
                let st = r.generate_stream(&ids[k],iters,params.as_ref().map(|(c,s)|(c,*s)),&mut |t| {out.push(t);true})?;
                println!("RESULT native {} {} {} {} {} {:?}",prompts[k].0,0,st.rounds,st.prefill_secs,st.verify_secs,out);
                Ok(())
            };
            let batch = |r: &mut cuda::Qwen4Cuda, name: &str, pairs: &[(usize,usize)], spec:bool| -> Result<()> {
                r.reset()?;
                for &(s,_) in pairs {r.reset_seq_slot(s)?;}
                let reqs:Vec<_>=pairs.iter().map(|&(s,k)|(s,ids[k].as_slice(),sample(k,0))).collect();
                let t=std::time::Instant::now();
                let first=r.prefill_ragged_slots(&reqs)?;
                let pf=t.elapsed().as_secs_f64();
                let mut outs:Vec<_>=first.into_iter().map(|x|vec![x]).collect();
                let mut rounds=0;
                let mut counts=Vec::new();
                let t=std::time::Instant::now();
                loop {
                    let pending:Vec<_>=(0..pairs.len()).filter(|&i|outs[i].len()<iters).collect();
                    if pending.is_empty(){break;}
                    let sl:Vec<_>=pending.iter().map(|&i|pairs[i].0).collect();
                    let pos:Vec<_>=pending.iter().map(|&i|ids[pairs[i].1].len()+outs[i].len()-1).collect();
                    let toks:Vec<_>=pending.iter().map(|&i|*outs[i].last().unwrap()).collect();
                    let samples:Vec<_>=pending.iter().map(|&i|sample(pairs[i].1,outs[i].len())).collect();
                    let generated=if spec && r.can_batched_spec(&sl,&pos){
                        rounds+=1;
                        let v=r.step_batched_spec_slots(&sl,&toks,&pos)?;
                        counts.push(v.iter().map(|row|row.len()).collect::<Vec<usize>>());
                        v
                    }else{
                        r.step_batched_slots(&sl,&toks,&pos,&samples)?.into_iter().map(|x|vec![x]).collect()
                    };
                    assert_eq!(generated.len(),pending.len());
                    for (&i,row) in pending.iter().zip(generated) {
                        assert!(!row.is_empty());
                        outs[i].extend(row);
                    }
                }
                let sec=t.elapsed().as_secs_f64();
                if !counts.is_empty(){println!("STEPS {name} {:?}",counts);}
                for (&(s,k),row) in pairs.iter().zip(outs.iter()){
                    println!("RESULT {name} {} {s} {rounds} {pf} {sec} {:?}",prompts[k].0,&row[..iters]);
                }
                Ok(())
            };
            let n=runner.n_slots;
            if !runner.has_draft() {
                for k in 0..2 {ordinary(&mut runner,k)?;}
            }
            if n==1 {return Ok(());}
            if !has("--no-single") {
                batch(&mut runner,"solo0",&[(0,0)],false)?;
                batch(&mut runner,"solo1",&[(1,0)],false)?;
            }
            batch(&mut runner,"pair",&[(0,0),(1,1)],false)?;
            if !has("--short") {
                batch(&mut runner,"swapped",&[(1,0),(0,1)],false)?;
                batch(&mut runner,"order",&[(1,1),(0,0)],false)?;
                batch(&mut runner,"clone",&[(0,0),(1,0)],false)?;
            }
            if runner.has_draft() && !verify_sampled && !has("--long") {
                batch(&mut runner,"spec",&[(0,0),(1,1)],true)?;
                if !has("--short") {
                    batch(&mut runner,"specorder",&[(1,1),(0,0)],true)?;
                    batch(&mut runner,"specclone",&[(0,0),(1,0)],true)?;
                }
            }
            if n>2 && !has("--long") {
                for b in [3usize, 4, 8, 16, 17, 32, 64] {
                    if b>n {break;}
                    let pairs:Vec<_>=(0..b).map(|s|(b-1-s,s%2)).collect();
                    batch(&mut runner,&format!("b{b}"),&pairs,false)?;
                    if runner.has_draft() && !verify_sampled {
                        batch(&mut runner,&format!("df{b}"),&pairs,true)?;
                    }
                }
            }
            return Ok(());
        }
