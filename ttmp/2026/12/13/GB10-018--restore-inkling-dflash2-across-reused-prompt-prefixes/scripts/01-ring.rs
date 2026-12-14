// Added temporarily to runner.rs so this test can compare all private draft KV bytes.
#[test]
fn gb18_ring_replay() -> anyhow::Result<()> {
    fn rings(r: &InklingCuda) -> Result<Vec<u8>> {
        r.stream.synchronize()?;
        let Some(InklingDraft::DFlash2 { model, .. }) = &r.mtp else { panic!("expected DFlash2") };
        let mut data=Vec::new();
        for b in model.k_rings.iter().chain(&model.v_rings) {
            let off=data.len();
            data.resize(off+b.len(),0);
            b.read(0,&mut data[off..])?;
        }
        Ok(data)
    }
    fn run(r:&mut InklingCuda, prompt:&[u32], label:&str, limit:usize, expected_hit:usize)
        -> Result<(Vec<u32>,Vec<u8>,usize,usize,usize)> {
        r.reset()?;
        let start=std::time::Instant::now();
        let mut delivered=0;
        let (out,st)=r.generate_stream(prompt,32,None,&mut |_|{delivered+=1;delivered<limit})?;
        let dt=start.elapsed().as_secs_f64();
        println!("CASE {label} prompt={} cache={} prefill={:.6} total={dt:.6} rounds={} drafted={} accepted={} pos={} mtp={} ids={out:?}",
            prompt.len(),st.cached_tokens,st.prefill_secs,st.rounds,st.drafted,st.accepted,r.pos(),r.mtp_len());
        assert_eq!(st.cached_tokens,expected_hit);
        assert_eq!(out.len(),limit);
        assert_eq!(r.pos(),r.mtp_len());
        Ok((out,rings(r)?,st.rounds,st.drafted,st.accepted))
    }
    fn same(label:&str,a:&(Vec<u32>,Vec<u8>,usize,usize,usize),b:&(Vec<u32>,Vec<u8>,usize,usize,usize)){
        assert_eq!(a.0,b.0);
        assert_eq!((a.2,a.3,a.4),(b.2,b.3,b.4));
        assert_eq!(a.1.len(),b.1.len());
        let changes=a.1.iter().zip(&b.1).filter(|(x,y)| x!=y).count();
        println!("RINGS {label} {} bytes {changes} different",a.1.len());
        assert_eq!(changes,0);
    }
    // One full prefill chunk exceeds one draft window. One additional token tests
    // the largest possible contribution from a restored ring for this chunk.
    let mut opts=CudaOpts::fast(true);
    opts.adaptive_spec=false;
    let chunk=4096;
    let mut r=InklingCuda::open_on_device_with_slots(
        Path::new("/home/manuel/data/inkling/models/Inkling-2-Mini"),
        Some(Path::new("../../../df2")),Device::get(0)?,32768,chunk,opts,1)?;
    println!("SIZES target={} snapshot_before={:?} regions={:?}",r.slot.local_state_bytes,
        r.prefix_cache.host_buf.as_ref().map(|b|b.len()),
        prefix_regions(&r.slot,r.mtp.as_ref()).map(|(_,n)|n).collect::<Vec<_>>());
    let p:Vec<u32>=(0..(chunk*2+1)).map(|i|371+(i%100) as u32).collect();
    let cold=run(&mut r,&p[..chunk+1],"cold",32,0)?;
    println!("SNAPSHOT {}",r.prefix_cache.host_buf.as_ref().unwrap().len());
    let mut branch=p.clone();
    branch[chunk]+=1;
    run(&mut r,&branch[..chunk+1],"different-tail-stop",3,chunk)?;
    let hit=run(&mut r,&p[..chunk+1],"after-stop",32,chunk)?;
    same("after-stop",&cold,&hit);
    let grown=run(&mut r,&p,"extend",32,chunk)?;
    let repeated=run(&mut r,&p,"new-boundary",32,2*chunk)?;
    same("extend",&grown,&repeated);
    let mut changed=p.clone();
    changed[chunk*2-1]+=1;
    run(&mut r,&changed,"different-prefix",32,0)?;
    let fresh=run(&mut r,&p,"rebuild",32,0)?;
    same("rebuild",&grown,&fresh);
    run(&mut r,&p[..2*chunk],"strict-prefix",32,0)?;
    let (logits,cached)=r.eval_logits(&p[..chunk+2])?;
    println!("EVAL {} {cached}",logits.len());
    assert_eq!(cached,chunk);
    Ok(())
}
