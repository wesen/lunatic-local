struct Ink2VocabRedArgs {
    const float* logits;
    const float* draft_logits;
    const int32_t* anchor_tok;
    float* part_vals;
    int32_t* part_idxs;
    int32_t* out_tok;
    const float* temp_ptr;
    const uint64_t* rng_ptr;
    int32_t rows;
    int32_t vocab_size;
    int32_t unpadded_vocab;
    int32_t num_parts;
};

LF_DEV float ink2_block_sum(float v, float* smem) {
    v = lf_warp_sum(v);
    int lane = threadIdx.x & 31;
    int wid = threadIdx.x >> 5;
    int nwarps = (blockDim.x + 31) >> 5;
    if (lane == 0) smem[wid] = v;
    __syncthreads();
    float sum = (lane < nwarps) ? smem[lane] : 0.f;
    sum = lf_warp_sum(sum);
    __syncthreads();
    return sum;
}
