#include "qwen4_dflash2.cu"
#include <cstdio>
int main() {
    cudaFuncAttributes attr{};
    auto e=cudaFuncGetAttributes(&attr,q4_df2_attn_ring);
    if(e!=cudaSuccess){printf("%s\n",cudaGetErrorString(e));return 1;}
    printf("q4_df2_attn_ring binary=%d reg=%d shared=%zu maxthreads=%d\n",
           attr.binaryVersion,attr.numRegs,attr.sharedSizeBytes,attr.maxThreadsPerBlock);
    return 0;
}
