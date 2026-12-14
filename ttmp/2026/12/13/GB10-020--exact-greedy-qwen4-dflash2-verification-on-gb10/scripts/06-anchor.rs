
// Instrumented tree exits forward_body after the layer-0 attention hyperconnection.
#[test]
fn gb20_anchor() -> Result<()> {
    fn words(buf: &DeviceBuffer, n: usize) -> Result<Vec<u16>> {
        let mut x=vec![0u16;n];
        buf.read(0,bytemuck::cast_slice_mut(&mut x))?;
        Ok(x)
    }
    // First 32 plain completions of long_prose in 01-matrix.txt, including the anchor.
    let ids: [i32;32] = [2, 561, 65209, 21440, 314, 8509, 14791, 733, 2133, 271, 2381, 1578, 11, 279, 10896, 314, 19820, 10903, 303, 17248, 23470, 682, 978, 12238, 1472, 264, 8720, 13311, 2218, 65793, 722, 321];
    let r=Qwen4Cuda::open(Path::new("../../../weights/q4"),None,32768,64,CudaOpts::fast(false))?;
    let s=&r.scratch;
    let h=r.cfg.hidden_size;
    let hc=r.cfg.hc_count;
    let lr=r.cfg.hc_lowrank;
    let n=lr+hc;
    let mut reference=None;
    for (m,verify) in [(1,false),(8,false),(8,true),(4,true),(12,true),(16,true),(32,true)] {
        s.tok_ids.write(0,bytemuck::cast_slice(&ids[..m]))?;
        r.forward_body(0,s.tok_ids.ptr(),m,0,0,verify,false,false,true)?;
        r.stream.synchronize()?;
        let x=words(&s.xn_hc,h*hc)?;
        let planes=if !verify && m>1 {8} else {2};
        let mut raw=vec![0f32;planes*m*n];
        s.hc_lo_inj.read(0,bytemuck::cast_slice_mut(&mut raw))?;
        let mut sum=vec![0f32;n];
        for split in 0..planes {
            for i in 0..n {sum[i]+=raw[split*m*n+i];}
        }
        let lo=words(&s.hc_lo_bf16,lr)?;
        let inj=words(&s.hc_inject,2*hc)?;
        let out=words(&s.mixed_bf16,h)?;
        let row=(x,sum,lo,inj,out);
        let refrow=reference.get_or_insert_with(||row.clone());
        let diff=|a:&[u16],b:&[u16]|a.iter().zip(b).filter(|(x,y)|x!=y).count();
        let inputs=diff(&row.0,&refrow.0);
        let down:Vec<_>=row.1.iter().zip(&refrow.1).enumerate().filter(|(_, (x,y))|x.to_bits()!=y.to_bits()).collect();
        let low=diff(&row.2,&refrow.2);
        let inj=diff(&row.3,&refrow.3);
        let mix=diff(&row.4,&refrow.4);
        println!("ANCHOR m={m} verify={verify} planes={planes} norm={inputs} down={} first={:?} low={low} inj_words={inj} mix={mix}",
            down.len(),down.first());
        assert_eq!(inputs,0);
        if verify {
            assert!(down.is_empty());
            if m<=16 {assert_eq!((low,inj,mix),(0,0,0));}
        }
    }
    Ok(())
}
