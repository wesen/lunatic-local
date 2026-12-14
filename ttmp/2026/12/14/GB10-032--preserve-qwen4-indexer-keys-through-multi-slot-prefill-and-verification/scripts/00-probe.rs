        if verify_parity {
            let output = flag_str("--output").unwrap();
            let slots=runner.n_slots;
            let budget=runner.cfg.indexer_budget;
            let step=runner.cfg.indexer_compress_ratio;
            let count=runner.chunk;
            assert_eq!((budget,step,count),(2048,4,4096));
            let mut text=String::new();
            for i in 0..count {
                text.push_str(&format!("Entry {i} belongs to zone {}. ",(i*31)%139));
            }
            let raw=tok.tokenize_segment(&text,false)?;
            let short=render("Write a complete, well-structured Python LRU cache class with get, put, and 5 unit tests.","off")?;
            for ids in [&short[..],&raw[..budget+step-1],&raw[..count+step-1]] {
                let n=ids.len();
                println!("INPUT {n} {ids:?}");
                runner.reset()?;
                for i in 0..slots {runner.reset_seq_slot(i)?;}
                if has("--serial-reference") {
                    assert_eq!(slots,1);
                    let mut out = Vec::new();
                    let result = runner.generate_stream(ids, iters+1, None, &mut |t| { out.push(t); true })?;
                    assert_eq!(result.rounds, 0);
                    assert_eq!(out.len(), iters+1);
                    let end = runner.gb32_committed_pools(0)?;
                    std::fs::write(format!("{output}-{n}-post.bin"), &end)?;
                    println!("SERIAL {slots} {n} {} {:?}", end.len(), out);
                    continue;
                }
                let reqs:Vec<_>=(0..slots).map(|i|(i,ids,None)).collect();
                let start=std::time::Instant::now();
                let toks=runner.prefill_ragged_slots(&reqs)?;
                let elapsed=start.elapsed().as_secs_f64();
                let pools=runner.gb32_committed_pools(0)?;
                for i in 1..slots {
                    assert_eq!(toks[0],toks[i]);
                    assert!(pools==runner.gb32_committed_pools(i)?,"copy differs at length={n} slot={i}");
                }
                println!("PRE {slots} {n} {elapsed} {} {:?}",pools.len(),toks);
                std::fs::write(format!("{output}-{n}.bin"),&pools)?;
                // Advance a single physical slot. Keep the other copy untouched as a control.
                let last=slots-1;
                let mut next=toks[last];
                let mut out=vec![next];
                for j in 0..iters {
                    next=runner.step_batched_slots(&[last],&[next],&[n+j],&[None])?[0];
                    out.push(next);
                }
                if slots>1 {assert!(pools==runner.gb32_committed_pools(0)?);}
                let end=runner.gb32_committed_pools(last)?;
                std::fs::write(format!("{output}-{n}-post.bin"),&end)?;
                println!("POST {slots} {n} {} {:?}",end.len(),out);
            }
            return Ok(());
        }
