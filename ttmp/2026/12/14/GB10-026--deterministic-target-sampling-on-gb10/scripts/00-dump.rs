    fn dump_decision(&self, emitted:usize, count:usize, w:usize) -> Result<()> {
        let offset=5683;
        if emitted > offset || emitted+count <= offset { return Ok(()) }
        let i=offset-emitted;
        let mut logits=vec![0.0f32; self.cfg.vocab_size];
        let mut x=vec![0u16; self.cfg.hidden_size];
        let mut word=[0i32];
        let mut params=[0f32;4];
        let mut seed=[0u64];
        self.scratch.logits_f32.read(i*logits.len()*4,bytemuck::cast_slice_mut(&mut logits))?;
        self.scratch.mixed_bf16.read(i*x.len()*2,bytemuck::cast_slice_mut(&mut x))?;
        self.scratch.out_toks.read(i*4,bytemuck::cast_slice_mut(&mut word))?;
        self.scratch.sample_seeds.read(i*8,bytemuck::cast_slice_mut(&mut seed))?;
        self.scratch.sample_temps.read(i*16,bytemuck::cast_slice_mut(&mut params))?;
        let mode=if w>1 {"draft"} else {"plain"};
        println!("AT {mode} emitted={emitted} consumed={count} width={w} i={i} token={} seed={} params={params:?}",word[0],seed[0]);
        let path=std::path::Path::new("ttmp/2026/12/14/GB10-026--deterministic-target-sampling-on-gb10/scripts");
        std::fs::write(path.join(format!("00-{mode}.f32")),bytemuck::cast_slice(&logits))?;
        std::fs::write(path.join(format!("00-{mode}.bf16")),bytemuck::cast_slice(&x))?;
        Ok(())
    }
