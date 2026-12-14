
impl Qwen4Cuda {
    pub fn gb32_committed_pools(&self, slot: usize) -> Result<Vec<u8>> {
        self.stream.synchronize()?;
        let state = &self.slots[slot];
        let n = state.pos / self.cfg.indexer_compress_ratio;
        let h = self.cfg.indexer_head_dim;
        let mut packed = vec![0; n * (h + 2) * state.qsa.len()];
        for (l,a) in state.qsa.iter().enumerate() {
            let block=&mut packed[l*n*(h+2)..(l+1)*n*(h+2)];
            a.idx_k_pool_and_sc.read(0,&mut block[..n*h])?;
            a.idx_k_pool_and_sc.read(self.scratch.max_pools*h,&mut block[n*h..])?;
        }
        Ok(packed)
    }
}
