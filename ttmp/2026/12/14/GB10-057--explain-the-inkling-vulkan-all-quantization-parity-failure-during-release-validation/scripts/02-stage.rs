    pub fn stages(&self, gpu: &Gpu, toks: &[u32]) -> Result<Vec<(String,Vec<u32>)>> {
        self.reset_state(gpu)?;
        let m=toks.len();
        let mut emb=vec![0.0f32; m*self.cfg.n_embd];
        let mut frame=[0u32;16];
        for (i,(&tok,out)) in toks.iter().zip(emb.chunks_mut(self.cfg.n_embd)).enumerate() {
            self.embed_token_f32(tok,out);
            frame[1+i]=self.cfg.tau(i).to_bits();
        }
        gpu.write_buf(&self.keep[self.i_cur],bytemuck::cast_slice(&emb))?;
        gpu.write_buf(&self.keep[self.i_frame],bytemuck::cast_slice(&frame))?;
        let steps=if m==1 {&self.steps} else {self.steps_batch.as_ref().unwrap()};
        let mut result=Vec::new();
        let mut start=0;
        for &(end,id,n,ref name) in &self.marks[m-1] {
            if end>start {
                let items: Vec<Item> = steps[start..end].iter()
                    .map(|InkStep(pi,push,gx,gy,bar)| Item::Dispatch2(&self.pipes[*pi],push,*gx,*gy,*bar)).collect();
                gpu.run_items(&items,1)?;
                start=end;
            }
            let mut values=vec![0u32;n];
            gpu.read_buf(&self.keep[id],bytemuck::cast_slice_mut(&mut values))?;
            result.push((name.clone(),values));
        }
        Ok(result)
    }
