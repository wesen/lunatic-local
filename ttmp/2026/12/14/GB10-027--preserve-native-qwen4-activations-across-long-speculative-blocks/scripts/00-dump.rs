    fn dump_decision(&self, emitted:usize, count:usize, w:usize) -> Result<()> {
        use std::sync::Mutex;
        static DRAFT:Mutex<Vec<(usize,usize,usize,Vec<u16>)>>=Mutex::new(Vec::new());
        let mut draft=DRAFT.lock().unwrap();
        let h=self.cfg.hidden_size;
        let mut x=vec![0u16; h*count];
        self.scratch.mixed_bf16.read(0,bytemuck::cast_slice_mut(&mut x))?;
        if w>1 {
            if emitted==1 {draft.clear()}
            for (i,row) in x.chunks(h).enumerate(){
                draft.push((emitted,i,w,row.to_vec()));
            }
        } else {
            let (start,i,width,a)=&draft[emitted-1];
            assert_eq!(start+i,emitted);
            let diff=x.iter().zip(a).filter(|(u,v)|u!=v).count();
            let first=x.iter().zip(a).position(|(u,v)|u!=v);
            let val=first.map(|j| (j,x[j],a[j]));
            println!("STATE {emitted} {} {start} {i} {width} {diff} {val:?}",self.slots[0].pos);
        }
        Ok(())
    }
