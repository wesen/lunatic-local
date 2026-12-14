        if verify_parity {
            let fixture = std::fs::read_to_string(flag_str("--example").unwrap())?;
            let seed = 7632647173703958409u64; // First published seed
            let cfg = cuda::CudaSampleCfg { temp: 0.6, top_k:20, top_p:0.95, min_p:0.0 };
            let control = cuda::CudaSampleCfg { temp:0.7, top_k:8, top_p:0.9, min_p:0.05 };
            let prose = "Write a thoughtful essay about how local AI inference changes personal computing.";
            let code = "Write a complete, well-structured Python LRU cache class with get, put, and 5 unit tests.";
            let mut prompts = vec![
                ("prime", prose, Some((&cfg,seed)), 32, false),
                ("structured", fixture.as_str(), Some((&cfg,seed)), iters, false),
                ("greedy", code, None, 128, false),
                ("prose", prose, Some((&cfg,seed)), 128, false),
                ("stop", prose, Some((&control,u64::MAX)), 128, true),
                ("code", code, Some((&control,37u64)), 128, false),
                ("wrap", prose, Some((&control,u64::MAX)), 128, false),
                ("repeat", prose, Some((&cfg,seed)), 128, false),
            ];
            if has("--solo") { prompts.truncate(2); }
            let run = |r:&mut cuda::Qwen4Cuda, label:&str| -> Result<Vec<Vec<u32>>> {
                let mut rows=Vec::new();
                for &(name,p,sample,cap,early) in &prompts {
                    let ids=render(p,"off")?;
                    r.reset()?;
                    let mut out=Vec::new();
                    let st=r.generate_stream(&ids,cap,sample,&mut |t| {
                        if t==tok.eos() || tok.extra_stops().contains(&t) {return false;}
                        out.push(t);
                        !early || out.len()<5
                    })?;
                    println!("ROW {label} {name} {} {} {} {} {} {:?} {:?}", st.prefill_secs,st.verify_secs,st.rounds,st.accepted,st.drafted,ids,out);
                    println!("METRIC {label} {name} n={} tps={} rounds={} acc={} drafted={}",out.len(),out.len().saturating_sub(1) as f64/st.verify_secs.max(1e-9),st.rounds,st.accepted,st.drafted);
                    rows.push(out);
                }
                Ok(rows)
            };
            let spec=run(&mut runner,"draft")?;
            drop(runner);
            let mut plain_opts=opts;
            plain_opts.load_mtp=false;
            let mut r=cuda::Qwen4Cuda::open(model_dir,None,ctx,chunk,plain_opts)?;
            let plain=run(&mut r,"plain")?;
            for (i,(a,b)) in spec.iter().zip(&plain).enumerate(){
                let common=a.iter().zip(b).take_while(|(x,y)|x==y).count();
                println!("COMPARE {} match={} equal_ids={} ndraft={} nplain={} first={:?} vs {:?}",prompts[i].0,a==b,common,a.len(),b.len(),a.get(common),b.get(common));
            }
            if !has("--solo") {
                for results in [&spec,&plain] {
                    assert_eq!(results[4],results[6][..5]);
                    assert_eq!(results[3],results[7]);
                    assert_eq!(results[0],results[3][..32]);
                }
            }
            anyhow::ensure!(spec==plain,"sampled token IDs differ");
            return Ok(());
        }
