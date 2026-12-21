#define LF_KERNEL(name, Args) extern "C" __global__ void name(const __grid_constant__ Args a)
#define LF_DEV static __device__ __forceinline__

// ---------------------------------------------------------------- PDL (04 preamble)
LF_DEV void lf_pdl_wait() {
#if LF_ARCH >= 900
    asm volatile("griddepcontrol.wait;" ::: "memory");
#endif
}
LF_DEV void lf_pdl_launch() {
#if LF_ARCH >= 900
    asm volatile("griddepcontrol.launch_dependents;" ::: "memory");
#endif
}

// ---------------------------------------------------------------- float bit keys
// `a ^ m` as an opaque integer op. NVVM rewrites `bits(f) | 0x80000000` / `bits(f) ^ 0x80000000`
// into `neg.f32(abs.f32(f))` / `neg.f32(f)` on sm_100a, and PTX abs/neg.f32 return a canonical
// NaN for NaN inputs, so a positive NaN's key became 0x7FFFFFFF (below every finite key) instead
// of 0xFFC00000 (above +inf). Every float→key transform goes through this.
LF_DEV uint32_t lf_xor_b32(uint32_t a, uint32_t m) {
    uint32_t r;
    asm("xor.b32 %0, %1, %2;" : "=r"(r) : "r"(a), "r"(m));
    return r;
}
// Monotone key `sign ? ~bits : bits | 0x80000000` (04 §4.5), bit-exact for NaN payloads.
LF_DEV uint32_t lf_f32_mono_key(float f) {
    const uint32_t b = __float_as_uint(f);
    return lf_xor_b32(b, (b >> 31) ? 0xFFFFFFFFu : 0x80000000u);
}

LF_DEV float lf_warp_sum(float v) {
#pragma unroll
    for (int o = 16; o > 0; o >>= 1) v += __shfl_xor_sync(0xffffffffu, v, o);
    return v;
}
