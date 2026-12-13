#include <cuda_runtime.h>
#include <cuda.h>
#include <cstdio>
int main(int argc, char **argv){
    cudaDeviceProp p{};
    auto err=cudaGetDeviceProperties(&p,0);
    if(err || cudaSetDevice(0)!=cudaSuccess) return 1;
    printf("%s cc=%d.%d SM=%d L2=%d optin_smem=%zu smem/SM=%zu threads/SM=%d bus=%d integrated=%d\n",p.name,p.major,p.minor,p.multiProcessorCount,p.l2CacheSize,p.sharedMemPerBlockOptin,p.sharedMemPerMultiprocessor,p.maxThreadsPerMultiProcessor,p.memoryBusWidth,p.integrated);
    for(int i=1;i<argc;i++){
        CUmodule m;
        auto result=cuModuleLoad(&m,argv[i]);
        const char *s;
        cuGetErrorName(result,&s);
        printf("%s %s\n",argv[i],s);
        if(!result)cuModuleUnload(m);
    }
}
