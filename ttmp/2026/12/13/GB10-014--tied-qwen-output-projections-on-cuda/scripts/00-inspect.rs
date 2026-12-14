// Staged as an isolated integration test to use the exact parser and sidecar API.
#[test]
fn inspect_dense() -> anyhow::Result<()> {
    let path = std::path::Path::new("../../../weights/dense/Qwen3.5-4B-Q4_K_M.gguf");
    let g = gguf::Gguf::open(path)?;
    let sc = sidecar::Sidecar::open(&path.with_extension("qsc"))?;
    let cfg = model::qwen35::Qwen35Config::from_gguf(&g)?;
    println!("cfg={cfg:?}");
    println!("head={} needs_rebuild={}",cfg.output_weight_name(),sc.needs_rebuild(&g));
    for name in ["token_embd.weight", "output.weight", "output_norm.weight"] {
        let tn = g.tensors.iter().find(|t|t.name==name);
        println!("{name} gguf={:?} qsc={:?}",
            tn.map(|t| (&t.dims, t.ty_raw, t.nbytes)), sc.tensor(name).map(|t| (&t.dims, t.canonical)));
    }
    Ok(())
}
