#!/usr/bin/env python3
"""Produce isolated grouped controller variants with the original reduction grouping.
Only valid here for rank 64, hidden 2304, T=1..16, modules=1 or 3 and block 256.
"""
from pathlib import Path
src=Path("crates/cuda/cu/inkling2_norm_res.cu").read_text()
begin=src.index("LF_KERNEL(ink2_ctrl_up_rows8_fp8,")
orig=src[begin:src.index("\n}",begin)+2]
# Keep the exact projection and the original last-CTA RMSNorm.
dot=orig[orig.index("            float gp0,"):orig.index("\n        }\n\n        const int num_by",orig.index("            float gp0,"))]
epilogue=orig[orig.index("            const volatile float* psq_v",orig.index("        const int num_by")):]
epilogue=epilogue[:epilogue.index("\n            return;")]
assert "float rstd" in epilogue and "lf_tobf" in epilogue and "out_row" in dot
for n in (2,4):
    print('LF_KERNEL(gb_ctrl_'+str(n)+', Ink2CtrlClusterFp8Args) {')
    print('    constexpr int group='+str(n)+';')
    print(r'''
    constexpr int h=2304, num_by=h/16;
    const int tok=blockIdx.x, tile=blockIdx.y, mi=blockIdx.z, tid=threadIdx.x;
    const int hw=tid>>4, sub=tid&15;
    const int slot_i=mi*a.tokens+tok;
    uint32_t gu[group],fu[group];
    float gs[group]={},fs[group]={};
    // Independent channels share one counter update and one input tile.
#pragma unroll
    for(int k=0;k<group;k++){
        int col=(tile*group+k)*16+hw;
        gu[k]=__ldg(((const uint32_t*)a.gf_codes[mi])+col*16+sub);
        fu[k]=__ldg(((const uint32_t*)a.gf_codes[mi])+(h+col)*16+sub);
        if(sub==0){
            gs[k]=__ldg(a.gf_scales[mi]+col);
            fs[k]=__ldg(a.gf_scales[mi]+h+col);
        }
    }
    lf_pdl_wait();
    __shared__ float s_lat[64],s_red[32],partial[group][8];
    __shared__ int last;
    if(tid<64)s_lat[tid]=lf_bf(a.scratch_hs[slot_i*64+tid]);
    __syncthreads();
    float* out_row=a.ctrl_outs+(int64_t)slot_i*h;
    float* part_sq=(float*)(a.ctrs+256);
#pragma unroll
    for(int k=0;k<group;k++){
        const int c_pre=(tile*group+k)*16+hw;
        float local_sq=0.f;
        uint32_t gu_pre=gu[k],fu_pre=fu[k];
        float g_sc=gs[k],f_sc=fs[k];''')
    print(dot)
    print(r'''
        float w=lf_warp_sum(local_sq);
        if((tid&31)==0) partial[k][tid>>5]=w;
    }
    __syncthreads();
    int wid=tid>>5, lane=tid&31;
    if(wid<group){
        float w=lf_warp_sum(lane<8 ? partial[wid][lane] : 0.f);
        if(lane==0) part_sq[slot_i*256+tile*group+wid]=w;
    }
    __syncthreads();
    if(tid==0){
        __threadfence();
        uint32_t prev;
        asm volatile("atom.add.acq_rel.gpu.u32 %0, [%1], 1;\n":"=r"(prev):"l"(a.ctrs+slot_i):"memory");
        last=(prev+1==num_by/group);
        if(last)atomicExch(a.ctrs+slot_i,0u);
    }
    __syncthreads();
    if(last){
        __threadfence();''')
    print(epilogue)
    print('        return;\n    }\n    lf_pdl_launch();\n}')
    print()
