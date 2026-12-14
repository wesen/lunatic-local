// SIMT scan of interleaved subsets. Use one block per (token, query head, batch).
// L is the number of lanes evaluating a single 128-element dot product.
// G independent groups accumulate softmax partials, then merge through shared memory.
template<int L, int G>
__global__ void split_attention(const __grid_constant__ Q4Df2AttnArgs a) {
    constexpr int D = 128 / L;
    static_assert(L * G >= 128 && G <= 32);
    __shared__ float ma[G], mass[G], numer[G][128], weight[G];
    lf_pdl_wait();
    const int tid = threadIdx.x, i = tid / L, lane = tid % L;
    const int h = blockIdx.x, t = blockIdx.y, b = blockIdx.z;
    const int kh = h / (a.nh / a.nkv);
    const int ctx = a.d_pos ? a.d_pos[b] : a.pos_offset;
    const int slot = a.d_slot_ids ? a.d_slot_ids[b] : 0;
    const int first = max(0, ctx + t - a.win + 1);
    const int end = ctx + (a.causal ? t + 1 : a.count);
    const int64_t base = ((int64_t)(b * a.count + t) * a.nh + h) * 128;
    float q[D], acc[D] = {};
#pragma unroll
    for (int j = 0; j < D; ++j)
        q[j] = lf_bf(a.q_raw[base + lane * D + j]) * rsqrtf(128.f);
    float m = -FLT_MAX, z = 0.f;
    for (int p = first + i; p < end; p += G) {
        const bool noise = p >= ctx;
        const int row = noise ? b * a.count + p - ctx : slot * a.win + (p % a.win);
        const int offset = (row * a.nkv + kh) * 128 + lane * D;
        const bf16_t *kp = (noise ? a.k_noise : a.k_ring) + offset;
        const bf16_t *vp = (noise ? a.v_noise : a.v_ring) + offset;
        float dot = 0.f;
#pragma unroll
        for (int j = 0; j < D; ++j) dot = fmaf(q[j], lf_bf(kp[j]), dot);
        const unsigned active = (0xffffffffu >> (32 - L)) << (tid & (32 - L));
#pragma unroll
        for (int delta = L/2; delta; delta >>= 1)
            dot += __shfl_xor_sync(active, dot, delta, L);
        const float next = fmaxf(m, dot);
        const float alpha = expf(m - next), prob = expf(dot - next);
        z = fmaf(z, alpha, prob);
        m = next;
#pragma unroll
        for (int j = 0; j < D; ++j) acc[j] = fmaf(acc[j], alpha, prob * lf_bf(vp[j]));
    }
    if (lane == 0) { ma[i] = m; mass[i] = z; }
#pragma unroll
    for (int j = 0; j < D; ++j) numer[i][lane * D + j] = acc[j];
    __syncthreads();
    if (tid < 32) {
        const float mx = lf_warp_max(tid < G ? ma[tid] : -FLT_MAX);
        const float v = tid < G ? expf(ma[tid] - mx) : 0.f;
        const float den = lf_warp_sum(tid < G ? mass[tid] * v : 0.f);
        if (tid < G) weight[tid] = v / den;
    }
    __syncthreads();
    if (tid < 128) {
        float sum = 0.f;
#pragma unroll
        for (int j = 0; j < G; ++j) sum = fmaf(numer[j][tid], weight[j], sum);
        a.out_bf16[base + tid] = lf_tobf(sum);
    }
    lf_pdl_launch();
}
