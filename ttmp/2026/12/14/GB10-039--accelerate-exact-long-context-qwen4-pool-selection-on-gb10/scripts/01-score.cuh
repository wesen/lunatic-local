// Test the existing grid-stride idea from q4_qsa_idx_score with the native
// execution path's BF16 queries, E4M3 keys, half scales and FP32 order.
template<int T>
__global__ void score(const __grid_constant__ Q4QsaAttendArgs a) {
    lf_pdl_wait();
    int row = blockIdx.y * T;
    int lane = threadIdx.x & 31;
    int warp = blockIdx.x * 8 + (threadIdx.x >> 5);
    int first = a.d_pos ? a.d_pos[0] : a.start_pos;
    int visible[T];
    float4 q[T][4];
#pragma unroll
    for (int t=0; t<T; ++t) {
        int m = row + t;
        int n = m < a.m ? (first + m + 1) / a.kpool : 0;
        visible[t] = n > a.top_pools ? n : 0;
        if (m < a.m && !visible[t] && !blockIdx.x && !threadIdx.x)
            a.sel_counts[m] = -1;
        if (warp < visible[t]) {
#pragma unroll
            for (int h=0; h<4; ++h) {
                uint2 b = __ldg((const uint2*)(a.idx_q_in + (m*4+h)*128 + lane*4));
                const bf16_t* v = (const bf16_t*)&b;
                q[t][h] = make_float4(lf_bf(v[0]),lf_bf(v[1]),lf_bf(v[2]),lf_bf(v[3]));
            }
        }
    }
    int end = (first + min(row + T, a.m)) / a.kpool;
    if (end <= a.top_pools) end=0;
    for (int p=warp; p<end; p+=gridDim.x*8) {
        uint32_t k = __ldg((const uint32_t*)(a.idx_k_pool + p*128 + lane*4));
        float scale = __half2float(__ldg(a.idx_k_pscale + p));
        uint32_t lo = q4_e4m3x2_to_f16x2((uint16_t)k);
        uint32_t hi = q4_e4m3x2_to_f16x2((uint16_t)(k >> 16));
        const __half* x = (const __half*)&lo;
        const __half* y = (const __half*)&hi;
        float k0=__half2float(x[0])*scale, k1=__half2float(x[1])*scale;
        float k2=__half2float(y[0])*scale, k3=__half2float(y[1])*scale;
#pragma unroll
        for (int t=0; t<T; ++t) {
            if (p < visible[t]) {
                float total = 0.f;
#pragma unroll
                for (int h=0; h<4; ++h) {
                    float4 v = q[t][h];
                    float d = fmaf(v.x,k0,fmaf(v.y,k1,fmaf(v.z,k2,v.w*k3)));
                    d = lf_warp_sum(d);
                    total += fmaxf(d,0.f)*0.0883883476f;
                }
                if (!lane) a.pool_scores[(row+t)*a.scores_stride + p]=total;
            }
        }
    }
    lf_pdl_launch();
}
