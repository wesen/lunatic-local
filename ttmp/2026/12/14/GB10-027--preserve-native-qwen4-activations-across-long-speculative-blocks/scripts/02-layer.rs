// Test-only, appended during compilation in the private tree.
#[test]
fn gb27_layer() -> Result<()> {
    let base=Path::new("../../../weights/q4");
    let mut r=Qwen4Cuda::open(base,None,16384,4096,CudaOpts::fast(false))?;
    let all=std::fs::read_to_string("../../ttmp/2026/12/14/GB10-027--preserve-native-qwen4-activations-across-long-speculative-blocks/scripts/02-ids.txt")?;
    let ids:Vec<u32>=all.split_whitespace().map(|x|x.parse().unwrap()).collect();
    // Identical prefill for all tested shapes. Last arg overrides long-path split count in the diagnostic.
    let mut cases=vec![(1,true,false),(16,false,false),(16,false,true),(16,true,false)];
    cases.extend((1..16).map(|m|(m,true,false)));
    for (run,(m,dense,override_split)) in cases.into_iter().enumerate(){
        r.reset()?;
        r.prefill_slot(0,&ids[..2035],None,false)?;
        let anchor=&ids[2035..2035+m];
        r.fill_ple_host_seq(0,anchor,false);
        let s=&r.scratch;
        s.tok_ids.write(0,bytemuck::cast_slice(anchor))?;
        s.d_pos.write(0,bytemuck::cast_slice(&[2035i32]))?;
        println!("CASE {run} m={m} dense={dense} four={override_split}");
        // With d_pos supplied, start_pos is normally ignored. Use it as a diagnostic marker.
        let marker=if override_split {11000} else {10000};
        r.forward_body(0,s.tok_ids.ptr(),m,marker,s.d_pos.ptr(),run!=0,false,false,dense)?;
        r.stream.synchronize()?;
    }
    Ok(())
}

fn trace_gb27(stream:&Stream, l:usize, buf:&DeviceBuffer, n:usize, point:&str, base:bool) -> Result<()> {
    use std::sync::Mutex;
    static GOLD:Mutex<Vec<(usize,String,Vec<u16>)>>=Mutex::new(vec![]);
    let mut refrows=GOLD.lock().unwrap();
    stream.synchronize()?;
    let mut row=vec![0u16;n];
    buf.read(0,bytemuck::cast_slice_mut(&mut row))?;
    if base {refrows.push((l,point.to_owned(),row)); return Ok(())}
    let original=&refrows.iter().find(|(layer,name,_)|*layer==l && name==point).unwrap().2;
    let mut diff=original.iter().zip(&row).enumerate().filter(|(_, (u,v))|u!=v);
    let first=diff.next().map(|(i,(x,y))|(i,x,y));
    if let Some(entry)=first {
        println!("DIFF {l} {point} {} {entry:?}",1+diff.count());
    } else if point=="final" || (point=="attention" && l<4) {println!("EQUAL {l} {point} {n}");}
    Ok(())
}
