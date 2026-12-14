// Compile-only API probe for the PDL experiment.
#include <cuda_runtime.h>
__global__ void dependent(int *p) {
    cudaGridDependencySynchronize();
    *p = 1;
    cudaTriggerProgrammaticLaunchCompletion();
}
cudaError_t probe(int* p) {
    cudaLaunchAttribute attr{};
    attr.id = cudaLaunchAttributeProgrammaticStreamSerialization;
    attr.val.programmaticStreamSerializationAllowed = 1;
    cudaLaunchConfig_t cfg{};
    cfg.gridDim = cfg.blockDim = dim3(1);
    cfg.attrs = &attr;
    cfg.numAttrs = 1;
    return cudaLaunchKernelEx(&cfg, dependent, p);
}
