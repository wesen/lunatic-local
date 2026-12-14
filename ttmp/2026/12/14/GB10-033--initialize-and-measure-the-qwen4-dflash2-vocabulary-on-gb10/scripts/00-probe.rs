        if verify_parity {
            use std::fs::read_to_string;
            let dir = std::path::PathBuf::from(flag_str("--cases").unwrap());
            let cfg = cuda::CudaSampleCfg { temp: 0.6, top_k:20, top_p:0.95, min_p:0.0, presence_penalty:1.0 };
            let selection = flag_str("--only");
            let seed_index = flag_usize("--seed-index", 0);
            let greedy = has("--greedy");
            let mut count = 0;
            for line in read_to_string(dir.join("cases.tsv"))?.lines() {
                let fields: Vec<_> = line.split('\t').collect();
                let (name, kind, effort) = (fields[0], fields[1], fields[2]);
                if kind != "warmup" && selection.as_ref().is_some_and(|s| !s.split(',').any(|item| item == kind || item == name)) {
                    continue;
                }
                let mut msgs = Vec::new();
                for role in if fields[3] == "2" { &["system", "user"][..] } else { &["user"][..] } {
                    let input = read_to_string(dir.join(format!("{name}-{role}")))?;
                    msgs.push(serve::qwen4_chat::Qwen4Message {
                        role: (*role).into(),
                        content: vec![serve::qwen4_chat::Qwen4ContentPart::Text(input)],
                        ..Default::default()
                    });
                }
                let (ids, _) = serve::qwen4_chat::render_qwen4_tokens(&tok, &msgs, None, None, Some(effort))?;
                let cap = fields[4].parse::<usize>()?.min(iters);
                let seed = fields[5+seed_index].parse::<u64>()?;
                let sample = if greedy { None } else { Some((&cfg,seed)) };
                runner.reset()?;
                let mut out = Vec::new();
                let mut stop = None;
                println!("BEGINROW {kind} {name} {seed} {cap} {} {greedy}", ids.len());
                let start = std::time::Instant::now();
                let st = runner.generate_stream(&ids, cap, sample, &mut |t| {
                    if t==tok.eos() || tok.extra_stops().contains(&t) {
                        stop = Some(t);
                        return false;
                    }
                    out.push(t);
                    true
                })?;
                let wall = start.elapsed().as_secs_f64();
                println!("METRIC {kind} {name} {} {} {} {} {} {} {} {} {}", ids.len(), out.len(), st.prefill_secs,
                    st.verify_secs, st.rounds, st.accepted, st.drafted, wall, stop.unwrap_or(u32::MAX));
                println!("PROMPT {name} {:?}", ids);
                println!("OUTPUT {name} {:?}", out);
                if kind != "warmup" { count += 1; }
            }
            anyhow::ensure!(count > 0, "no cases");
            return Ok(());
        }
