
// Real Qwen4 logits from the differing position, and two broad synthetic controls.
#[test]
fn gb26_score_replay() -> Result<()> {
    use cuda::params::Ink2VocabRedArgs;
    use cuda::runtime::Event;
    let Some((_dev,ctx,stream,kernels))=maybe_gpu() else {panic!("no GPU")};
    let base=std::path::Path::new("../../ttmp/2026/12/14/GB10-026--deterministic-target-sampling-on-gb10/scripts");
    let load=|name:&str| -> Result<Vec<f32>> {
        let file=std::fs::read(base.join(name))?;
        Ok(bytemuck::cast_slice(&file).to_vec())
    };
    let plain=load("00-plain.f32")?;
    let draft=load("00-draft.f32")?;
    let n=plain.len();
    let mut shifted=vec![0f32;n];
    // Make sure the two strongest logits occupy the last warp.
    for (j,&v) in draft.iter().enumerate(){shifted[(j+896)%n]=v;}
    let mut flat=vec![0.75f32;n];
    flat[0]=1.; flat[n-1]=0.99;
    let mmax=16;
    let dx=DeviceBuffer::alloc(&ctx,n*mmax*4)?;
    let ds=DeviceBuffer::alloc(&ctx,mmax*8)?;
    let dt=DeviceBuffer::alloc(&ctx,mmax*16)?;
    let out=DeviceBuffer::alloc(&ctx,mmax*4)?;
    let start=Event::new_timed(&ctx)?;
    let stop=Event::new_timed(&ctx)?;
    for (case,row,k) in [("plain",&plain,20.),("draft",&draft,20.),("shifted",&shifted,20.),("flat",&flat,2.),("unbounded",&plain,0.)] {
        let seeds=vec![12929778519495673272u64;mmax];
        let params=vec![[0.6f32,0.95,0.0,k];mmax];
        dx.write(0,bytemuck::cast_slice(&row.repeat(mmax)))?;
        ds.write(0,bytemuck::cast_slice(&seeds))?;
        dt.write(0,bytemuck::cast_slice(&params))?;
        for m in [1,4,8,16] {
            let mut a=Ink2VocabRedArgs {
                logits:dx.ptr(),out_tok:out.ptr(),temp_ptr:dt.ptr(),rng_ptr:ds.ptr(),
                vocab_size:n as i32,unpadded_vocab:n as i32,rows:m as i32,..Default::default()
            };
            let cfg=LaunchConfig::new([m as u32,1,1],[256,1,1],&stream);
            unsafe {kernels.launch("ink2_sample_rows_f32",&cfg,&mut a)?;}
            stream.synchronize()?;
            let mut us=vec![];
            let mut words=std::collections::BTreeSet::new();
            for _ in 0..9 {
                start.record(&stream)?;
                for _ in 0..32 {
                    unsafe {kernels.launch("ink2_sample_rows_f32",&cfg,&mut a)?;}
                }
                stop.record(&stream)?;
                stop.synchronize()?;
                us.push(stop.elapsed_ms(&start)?*1000.0/32.);
                let mut picked=vec![0u32;m];
                out.read(0,bytemuck::cast_slice_mut(&mut picked))?;
                words.extend(picked);
            }
            us.sort_by(f32::total_cmp);
            println!("SAMPLER {case} {m} us {} ids {words:?} sorted {us:?}",us[4]);
        }
    }
    Ok(())
}
