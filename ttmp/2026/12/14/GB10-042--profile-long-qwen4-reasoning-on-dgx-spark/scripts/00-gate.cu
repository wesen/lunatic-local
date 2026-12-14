// Show whether the driver API can bracket a late subset of a CUDA run on this host.
#include <cudaProfiler.h>
#include <cuda_runtime.h>
#include <cstdio>

__global__ void before_capture() {}
__global__ void inside_capture() {}
__global__ void after_capture() {}

int main() {
    before_capture<<<1, 1>>>();
    if (cudaDeviceSynchronize() != cudaSuccess) return 1;
    if (cuProfilerStart() != CUDA_SUCCESS) return 2;
    inside_capture<<<1, 1>>>();
    if (cudaDeviceSynchronize() != cudaSuccess) return 3;
    if (cuProfilerStop() != CUDA_SUCCESS) return 4;
    after_capture<<<1, 1>>>();
    if (cudaDeviceSynchronize() != cudaSuccess) return 5;
    std::puts("PROBE completed all launches");
}
