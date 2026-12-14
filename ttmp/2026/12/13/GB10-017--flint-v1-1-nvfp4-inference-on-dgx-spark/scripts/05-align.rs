    if do_prefill_parity {
        let cfg=cuda::flint::FlintCudaConfig::from_gguf(&g)?;
        println!("CONFIG layers={} swa={} global={} experts={} used={} n_swa={} dim={} heads={} kv={}",
                 cfg.n_layer,cfg.n_swa_layers(),cfg.n_global_layers(),cfg.n_expert,cfg.n_expert_used,
                 cfg.n_swa,cfg.head_dim,cfg.n_head,cfg.n_kv);
        for marker in ["<think>","</think>","<|assistant|>","<|user|>"] {
            println!("MARKER {marker} {:?} {:?}",tok.special_id(marker),tok.encode(marker)?);
        }
        let cuda::CudaEngine::FlintTp1(ref mut runner)=eng else {anyhow::bail!("TP1 expected")};
        let base=tok.encode("The quick brown fox jumps over the lazy dog near the sunlit river bank while birds sing softly in the tall oak trees above the quiet valley. ")?;
        let ids:Vec<_>=base.iter().copied().cycle().take(prompt_len).collect();
        println!("INPUT {} {base:?}",ids.len());

        // Same 16 targets as --prefill-parity, then replay them under every other partition.
        let mut reference:Vec<(u32,Vec<f32>)>=Vec::new();
        for &part in &[0,prompt_len,prompt_len/2,prompt_len-1,1,0] {
            runner.reset()?;
            let time=Instant::now();
            let mut next=0;
            if part==0 {
                for (i,&id) in ids.iter().enumerate(){next=runner.step_m1(id,i)?;}
            } else {
                for chunk in ids.chunks(part){next=runner.prefill(chunk)?;}
            }
            let secs=time.elapsed().as_secs_f64();
            let mut row=(next,runner.read_local_logits()?);
            let mut observed=vec![];
            let mut reports=Vec::new();
            for i in 0..16 {
                let (chosen,logits)=row;
                anyhow::ensure!(logits.iter().all(|z|z.is_finite()),"nonfinite logits");
                let mut top:Vec<usize>=(0..logits.len()).collect();
                top.select_nth_unstable_by(4,|&a,&b|logits[b].total_cmp(&logits[a]).then(a.cmp(&b)));
                top.truncate(5);
                top.sort_by(|&a,&b|logits[b].total_cmp(&logits[a]).then(a.cmp(&b)));
                let best=top.iter().map(|&id|(id,logits[id])).collect::<Vec<_>>();
                anyhow::ensure!(logits[chosen as usize]==best[0].1,"argmax mismatch");
                let token=reference.get(i).map_or(chosen,|x|x.0);
                if let Some((_,ref_scores))=reference.get(i) {
                    let (mut aa,mut bb,mut ab,mut sum,mut high,mut diff)=(0f64,0f64,0f64,0f64,0f64,0usize);
                    for (&a,&b) in ref_scores.iter().zip(&logits) {
                        let (x,y)=(a as f64,b as f64);
                        aa+=x*x;bb+=y*y;ab+=x*y;sum+=(x-y)*(x-y);
                        high=high.max((x-y).abs());diff+=usize::from(x!=y);
                    }
                    reports.push((i,chosen,token,ab/(aa*bb).sqrt(),(sum/aa).sqrt(),high,diff,logits[token as usize]-best[0].1,best));
                } else {
                    println!("GOLD {i} {chosen} gap {} top {:?}",best[0].1-best[1].1,best);
                    reference.push((chosen,logits));
                }
                observed.push(chosen);
                if i<15 {row=runner.step_logits(token,ids.len()+i)?;} else {break;}
            }
            for (i,act,expected,cos,rel,max,diff,delta,top) in reports {
                println!("FORCED {part} {i} {act} {expected} {cos:.10} {rel:.10} {max:.8} {diff} {delta:.8} {top:?}");
            }
            println!("ROWS {part} {secs:.9} {observed:?}");
            if part==prompt_len {
                runner.reset()?;
                let mut id=runner.prefill(&ids)?;
                let mut free=vec![id];
                for i in 0..15 {id=runner.step_m1(id,ids.len()+i)?;free.push(id);}
                let gold=reference.iter().map(|x|x.0).collect::<Vec<_>>();
                println!("FREE grouped {free:?} {:?}",tok.decode(&free)?);
                println!("FREE stepped {gold:?} {:?}",tok.decode(&gold)?);
            }
        }
        return Ok(());
    }
