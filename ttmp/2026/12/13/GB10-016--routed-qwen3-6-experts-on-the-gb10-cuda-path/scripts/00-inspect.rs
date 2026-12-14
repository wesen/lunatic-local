// Install as a transient integration test in the Spark working copy.
#[test]
fn inspect_routed_qwen() -> anyhow::Result<()> {
    let path = std::path::Path::new("../../../weights/moe/Qwen3.6-35B-A3B-UD-IQ4_XS.gguf");
    let g = gguf::Gguf::open(path)?;
    let cfg = model::qwen35::Qwen35Config::from_gguf(&g)?;
    println!("cfg={cfg:?}");
    let mut types = std::collections::BTreeMap::new();
    for t in &g.tensors {
        if !t.name.starts_with("blk.") || t.name.starts_with("blk.0.") || t.name.starts_with("blk.3.") ||
            t.name.starts_with(&format!("blk.{}.",cfg.n_layer())) {
            println!("{} {:?} {:?} {}",t.name,t.dims,t.ty,t.nbytes);
        }
        if t.name.contains(".ffn_") {
            let suffix=t.name.splitn(3,'.').last().unwrap();
            let key=format!("{suffix} {:?}",t.ty);
            let item=types.entry(key).or_insert((0,0));
            item.0+=1;item.1+=t.nbytes;
        }
    }
    for (k,v) in types {println!("FFN {k} rows={} bytes={}",v.0,v.1);}
    println!("CUDA config before change: {:?}", cuda::qwen35::Qwen35CudaConfig::from_gguf(&g));
    Ok(())
}
