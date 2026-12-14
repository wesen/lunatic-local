    if verify_parity {
        use std::io::Write;
        let rows: &[(&str, &[u32])] = FIXED_ROWS;
        println!("ARM {mask} taps={} {:?}", runner.has_mtp(),runner.opts());
        assert!(!runner.has_mtp());
        let path=format!("m{mask}.bin");
        let mut f=std::io::BufWriter::new(std::fs::File::create_new(&path)?);
        let mut data=Vec::with_capacity(200058*4);
        for &(name,ids) in rows {
            assert_eq!(ids.len(),512);
            runner.reset()?;
            let _=runner.prefill(&ids[..255],false)?;
            for j in 256..512 {
                let (pred,z)=runner.step_logits(ids[j-1],j-1)?;
                assert_eq!(z.len(),200058);
                assert!(z.iter().all(|x|x.is_finite() && *x<=z[pred as usize]));
                data.clear();
                for v in &z { data.extend_from_slice(&v.to_le_bytes()); }
                f.write_all(&data)?;
                println!("TARGET {name} {j} {} {pred} {} {}",ids[j],z[pred as usize],z[ids[j] as usize]);
            }
        }
        f.flush()?;
        assert_eq!(std::fs::metadata(&path)?.len(),768*200058*4);
        return Ok(());
    }
