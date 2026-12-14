// T verification tokens and R output rows per warp. Keep per-token FMA order
// and the exact original partition of K among lanes. Only full tiles launch.
template<int T, int R, int U>
__global__ void tile(const __grid_constant__ Q4HcMixArgs a) {
    lf_pdl_wait();
    const int n = a.lr + (a.has_inject ? a.hc : 0);
    const int row = (blockIdx.x * 4 + (threadIdx.x >> 5)) * R;
    if (row >= n) { lf_pdl_launch(); return; }
    const int m = blockIdx.z * T;
    const int lane = threadIdx.x & 31;
    const int sk = blockIdx.y;
    constexpr int K = 8192;
    const uint8_t* w = ((const uint8_t*)a.w_down_codes) + row * K + sk * 4096;
    const bf16_t* x = a.xn_bf16 + m * K + sk * 4096;
    float sum[R][T] = {};
#pragma unroll U
    for (int stripe = 0; stripe < 8; ++stripe) {
        int col = (stripe * 32 + lane) * 16;
        uint4 packed[R], in[T][2];
#pragma unroll
        for (int r = 0; r < R; ++r)
            packed[r] = __ldg((const uint4*)(w + r * K + col));
#pragma unroll
        for (int t = 0; t < T; ++t) {
            in[t][0] = __ldg((const uint4*)(x + t * K + col));
            in[t][1] = __ldg((const uint4*)(x + t * K + col + 8));
        }
#pragma unroll
        for (int p = 0; p < 8; ++p) {
#pragma unroll
            for (int r = 0; r < R; ++r) {
                uint32_t hv = q4_e4m3x2_to_f16x2(((const uint16_t*)&packed[r])[p]);
                const __half* pair = (const __half*)&hv;
                float a0 = __half2float(pair[0]);
                float a1 = __half2float(pair[1]);
#pragma unroll
                for (int t = 0; t < T; ++t) {
                    const bf16_t* xi = (const bf16_t*)&in[t][p >> 2] + 2 * (p & 3);
                    sum[r][t] = fmaf(a0, lf_bf(xi[0]), sum[r][t]);
                    sum[r][t] = fmaf(a1, lf_bf(xi[1]), sum[r][t]);
                }
            }
        }
    }
#pragma unroll
    for (int r = 0; r < R; ++r) {
        float sc = __ldg((const float*)a.w_down_scales + row + r);
#pragma unroll
        for (int t = 0; t < T; ++t) {
            float v = lf_warp_sum(sum[r][t]);
            if (lane == 0) a.part_buf[(sk * a.m + m + t) * n + row + r] = v * sc;
        }
    }
    lf_pdl_launch();
}
