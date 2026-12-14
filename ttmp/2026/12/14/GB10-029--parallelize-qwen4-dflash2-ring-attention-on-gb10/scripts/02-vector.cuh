// Two 128-bit loads for K,V per lane and key. Q query heads share the K,V pair.
// This prototype is restricted to the Qwen4 16:2:128, causal, 2048-position geometry.
template<int G, int Q>
__global__ void vec_attention(const __grid_constant__ Q4Df2AttnArgs a) {
    static_assert(G * 16 >= 128 && G <= 32);
    __shared__ float ma[Q][G], mass[Q][G], numer[Q][G][128], weight[Q][G];
    lf_pdl_wait();
    const int tid = threadIdx.x, i = tid / 16, lane = tid % 16;
    const int h = blockIdx.x * Q, t = blockIdx.y, b = blockIdx.z;
    const int kh = h / 8;
    const int ctx = a.d_pos ? a.d_pos[b] : a.pos_offset;
    const int slot = a.d_slot_ids ? a.d_slot_ids[b] : 0;
    const int first = max(0, ctx + t - 2047);
    const int end = ctx + t + 1;
    const int base = ((b * a.count + t) * 16 + h) * 128;
    float q[Q][8], acc[Q][8] = {}, m[Q], z[Q] = {};
#pragma unroll
    for (int r = 0; r < Q; ++r) {
        m[r] = -FLT_MAX;
        const uint4 raw = *(const uint4*)(a.q_raw + base + r * 128 + lane * 8);
#pragma unroll
        for (int j = 0; j < 8; ++j)
            q[r][j] = lf_bf(((const bf16_t*)&raw)[j]) * rsqrtf(128.f);
    }
    for (int p = first + i; p < end; p += G) {
        const bool noise = p >= ctx;
        const int row = noise ? b * a.count + p - ctx : slot * 2048 + (p & 2047);
        const int offset = (row * 2 + kh) * 128 + lane * 8;
        const uint4 k = *(const uint4*)((noise ? a.k_noise : a.k_ring) + offset);
        const uint4 v = *(const uint4*)((noise ? a.v_noise : a.v_ring) + offset);
#pragma unroll
        for (int r = 0; r < Q; ++r) {
            float dot = 0.f;
#pragma unroll
            for (int j = 0; j < 8; ++j) dot = fmaf(q[r][j], lf_bf(((const bf16_t*)&k)[j]), dot);
#pragma unroll
            for (int delta = 8; delta; delta >>= 1)
                dot += __shfl_xor_sync(0xffffu << (tid & 16), dot, delta, 16);
            const float next = fmaxf(m[r], dot);
            const float alpha = expf(m[r] - next), prob = expf(dot - next);
            z[r] = fmaf(z[r], alpha, prob);
            m[r] = next;
#pragma unroll
            for (int j = 0; j < 8; ++j) acc[r][j] = fmaf(acc[r][j], alpha, prob * lf_bf(((const bf16_t*)&v)[j]));
        }
    }
#pragma unroll
    for (int r = 0; r < Q; ++r) {
        if (lane == 0) { ma[r][i] = m[r]; mass[r][i] = z[r]; }
#pragma unroll
        for (int j = 0; j < 8; ++j) numer[r][i][lane * 8 + j] = acc[r][j];
    }
    __syncthreads();
    if (tid < Q * 32) {
        const int r = tid / 32, j = tid & 31;
        const float mx = lf_warp_max(j < G ? ma[r][j] : -FLT_MAX);
        const float v = j < G ? expf(ma[r][j] - mx) : 0.f;
        const float den = lf_warp_sum(j < G ? mass[r][j] * v : 0.f);
        if (j < G) weight[r][j] = v / den;
    }
    __syncthreads();
    for (int d = tid; d < Q * 128; d += G * 16) {
        float sum = 0.f;
#pragma unroll
        for (int j = 0; j < G; ++j) sum = fmaf(numer[d/128][j][d%128], weight[d/128][j], sum);
        a.out_bf16[base + d] = lf_tobf(sum);
    }
    lf_pdl_launch();
}
