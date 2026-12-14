        if verify_parity {
            let available=runner.gb43_allocations();
            let slots=runner.n_slots;
            let text=render("Write a complete, well-structured Python LRU cache class with get, put, and 5 unit tests.", "off")?;
            anyhow::ensure!(text.len()<=64 && slots>1);
            let batches: Vec<usize>=if slots==64 {vec![5,9,16,32,64]} else {vec![slots]};
            for active in batches {
                let need=active*16;
                anyhow::ensure!(available.0>=need && available.1>=need && available.2>=need,"insufficient space for {need}");
                let ids:Vec<usize>=(0..active).rev().collect();
                runner.reset()?;
                for &s in &ids {runner.reset_seq_slot(s)?;}
                let reqs:Vec<_>=ids.iter().map(|&i|(i,text.as_slice(),None)).collect();
                let mut anchors=runner.prefill_ragged_slots(&reqs)?;
                let mut pos=vec![text.len();active];
                let mut responses:Vec<Vec<u32>>=anchors.iter().map(|&v|vec![v]).collect();
                // One ordinary proposal followed by one forced history extension and one
                // more ordinary round. The last call consumes the extended round's state.
                for expected in [8,16,8] {
                    anyhow::ensure!(runner.can_batched_spec(&ids,&pos));
                    let rows=runner.step_batched_spec_slots(&ids,&anchors,&pos)?;
                    anyhow::ensure!(runner.gb43_width()==expected && rows.len()==active);
                    for (i,row) in rows.iter().enumerate() {
                        anyhow::ensure!(row==&rows[0] && !row.is_empty() && row.len()<=expected);
                        responses[i].extend(row);
                        anchors[i]=*row.last().unwrap();
                        pos[i]+=row.len();
                    }
                    println!("CHECK {active} {expected} {} {:?}",pos[0],rows[0]);
                }
                anyhow::ensure!(responses.iter().all(|row|row==&responses[0]));
                println!("IDS {active} {:?}",responses[0]);
            }
            return Ok(());
        }
