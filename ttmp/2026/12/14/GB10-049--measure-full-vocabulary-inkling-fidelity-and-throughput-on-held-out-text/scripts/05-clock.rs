    if verify_parity {
        let rows: &[(&str, &[u32])] = FIXED_ROWS;
        assert!(!runner.has_mtp());
        println!("ARM {mask} {:?}",runner.opts());
        // Warm the M=1 graph on a real row. Prompt caching is disabled for this experiment.
        let warm=rows[0].1;
        runner.reset()?;
        runner.prefill(&warm[..255],false)?;
        let _=runner.step_m1(warm[255],255)?;
        let _=runner.step_m1(warm[256],256)?;
        for &(name,ids) in rows {
            assert_eq!(ids.len(),512);
            runner.reset()?;
            let mut preds=Vec::with_capacity(256);
            let start=std::time::Instant::now();
            let _=runner.prefill(&ids[..255],false)?;
            let elapsed=start.elapsed().as_nanos();
            let start=std::time::Instant::now();
            for j in 256..512 {
                preds.push(runner.step_m1(ids[j-1],j-1)?);
            }
            let steps=start.elapsed().as_nanos();
            println!("CLOCK {mask} {name} {elapsed} {steps} {preds:?}");
        }
        return Ok(());
    }
