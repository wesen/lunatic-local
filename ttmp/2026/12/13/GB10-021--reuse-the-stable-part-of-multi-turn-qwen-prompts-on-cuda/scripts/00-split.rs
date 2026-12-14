
// Inspect both choices before attributing a different answer to state copying.
            println!("OUTPUT cached={cached_out:?} cold={cold_out:?}");
            for split in [hit, p1.len(), eng.chunk()] {
                if split>=p2.len() {continue;}
                eng.reset()?;
                if split>0 {eng.prefill(&p2[..split],false)?;}
                let (ids,st)=eng.generate_stream(&p2[split..],16,None,&mut |_|true)?;
                println!("SPLIT n={split} tail={} pf={} cached_equal={} fresh_equal={} ids={ids:?}",
                    p2.len()-split,st.prefill_secs,ids==cached_out,ids==cold_out);
            }
