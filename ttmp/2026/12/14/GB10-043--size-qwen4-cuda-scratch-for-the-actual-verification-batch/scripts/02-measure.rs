
impl Qwen4Cuda {
    pub fn gb43_allocations(&self) -> (usize,usize,usize) {
        let s=&self.scratch;
        let ver=s.gdn_tap_k.len()+s.gdn_tap_v.len()+s.gdn_tap_beta.len()
            +s.gdn_tap_decay.len()+s.gdn_tap_qkv.len()+s.argmax_scratch.len()
            +s.out_toks.len()+s.verify_toks_host.len()+s.b_slot_pos.len()
            +s.b_out_qsa.len()+s.logits_f32.len();
        let trunk=s.tok_ids.len()/4;
        let commit=self.dflash2.as_ref().unwrap().max_commit;
        let taps=s.out_toks.len()/4;
        assert_eq!(s.logits_f32.len(),s.logits_cap*self.cfg.vocab_size*4);
        assert_eq!(s.gdn_tap_k.len(),self.cfg.num_gdn_layers()*taps*self.cfg.gdn_key_dim()*4);
        assert_eq!(s.b_out_qsa.len(),self.cfg.num_qsa_layers()*taps*5*8);
        assert_eq!(s.res_hc.len(),trunk*self.cfg.hc_dim()*2);
        assert_eq!(s.df2_taps.len(),trunk*5*self.cfg.hidden_size*2);
        println!("ALLOC {} {} {trunk} {commit} {taps} {} {ver}",self.n_slots,self.chunk,s.logits_cap);
        (trunk,commit,taps)
    }
    pub fn gb43_width(&self) -> usize { self.cur_batch_spec_w }
}
