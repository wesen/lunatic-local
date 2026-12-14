    if verify_parity {
        // Input IDs and predecessor IDs are fixed. No result feeds back into the prefix.
        let rows: &[(&str, &[u32], &[u32], &[u32], &[u32])] = FIXED_ROWS;
        let probe = std::env::args().any(|x| x=="--probe-one");
        let both = std::env::args().any(|x| x=="--both-histories");
        println!("ARM {mask} taps={} {:?}", runner.has_mtp(),runner.opts());
        for &(name, prompt, external, local, prior) in rows {
            for (source, forced, archived) in [("external",external,prior),("native",local,local)] {
                if source=="native" && !both { continue; }
                runner.reset()?;
                let first=runner.prefill(prompt,runner.has_mtp())?;
                println!("FIRST {source} {name} {} {} {}",prompt.len(),first,forced[0]);
                for j in 1..forced.len() {
                    let pos=prompt.len()+j-1;
                    let (pred, z)=runner.step_logits(forced[j-1],pos)?;
                    assert!(z.iter().all(|x| x.is_finite()));
                    let y=forced[j] as usize;
                    let lead=pred as usize;
                    let max=z[lead];
                    let mut second=usize::MAX;
                    let mut val=f32::NEG_INFINITY;
                    let mut rank=1;
                    let mut total=0.0f64;
                    for (i,&v) in z.iter().enumerate() {
                        assert!(v<=max);
                        if i!=lead && v>val { second=i; val=v; }
                        if v>z[y] || (v==z[y] && i<y) { rank+=1; }
                        total+=f64::from(v-max).exp();
                    }
                    // Report scores relative to the same log partition for cross-engine comparison.
                    let l=f64::from(max)+total.ln();
                    let lp=|i:usize| f64::from(z[i])-l;
                    println!("SCORE {source} {name} {j} {pred} {second} {y} {rank} {:.9} {:.9} {:.9} {} {:.9}",
                             lp(lead),lp(second),lp(y),archived[j],lp(archived[j] as usize));
                    if probe { return Ok(()); }
                }
            }
        }
        return Ok(());
    }
