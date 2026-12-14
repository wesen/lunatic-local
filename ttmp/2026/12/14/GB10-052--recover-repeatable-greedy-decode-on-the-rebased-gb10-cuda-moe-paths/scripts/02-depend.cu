// PDL may start the consumer while this producer still has to write its BF16 vector.
// The required result is an exact dot product of K ones, for each token and output row.
#include "qsc_gemv.cu"
#include <vector>
#include <cstdlib>
#include <cstdio>
#define CHECK(call) do { cudaError_t e=(call); if(e!=cudaSuccess){std::fprintf(stderr,"%d %s %s\n",__LINE__,#call,cudaGetErrorString(e));std::exit(1);} }while(0)
__global__ void write_activation(bf16_t* dst,int k,int spin) {
    cudaTriggerProgrammaticLaunchCompletion();
    for (int i=0;i<spin;i++) __nanosleep(64);
    for (int i=threadIdx.x;i<k;i+=blockDim.x) dst[blockIdx.x*k+i]=__float2bfloat16(1.f);
}
template <class T, class F>
int run(const char* label, F f, int fmt, int grid_rows, int m, bool serial, int spin) {
    constexpr int k=2048,n=256;
    std::vector<T> weights(k*n,T(1.f));
    std::vector<float> output(n*m);
    T* mat; bf16_t* x; float* y; cudaStream_t stream;
    CHECK(cudaStreamCreate(&stream));
    CHECK(cudaMalloc(&mat,weights.size()*sizeof(T)));
    CHECK(cudaMalloc(&x,m*k*sizeof(*x)));
    CHECK(cudaMalloc(&y,n*m*sizeof(float)));
    CHECK(cudaMemcpy(mat,weights.data(),k*n*sizeof(T),cudaMemcpyHostToDevice));
    CHECK(cudaMemsetAsync(x,0,k*m*sizeof(*x),stream));
    CHECK(cudaMemsetAsync(y,0xff,n*m*sizeof(float),stream));
    QscLinearArgs a{};
    a.codes=(const uint8_t*)mat;
    a.x=x; a.out=y; a.m=m; a.n=n; a.k=k; a.fmt=fmt; a.mode=1;
    cudaLaunchAttribute attr{};
    attr.id=cudaLaunchAttributeProgrammaticStreamSerialization;
    attr.val.programmaticStreamSerializationAllowed=1;
    cudaLaunchConfig_t cfg{};
    cfg.stream=stream;
    cfg.gridDim=dim3(n/grid_rows);
    cfg.blockDim=dim3(128);
    if(!serial) {cfg.attrs=&attr; cfg.numAttrs=1;}
    // Capture both kernels so host first-launch latency cannot serialize the producer.
    cudaGraph_t graph; cudaGraphExec_t exec;
    CHECK(cudaStreamBeginCapture(stream,cudaStreamCaptureModeThreadLocal));
    write_activation<<<m,256,0,stream>>>(x,k,spin);
    CHECK(cudaGetLastError());
    CHECK(cudaLaunchKernelEx(&cfg,f,a));
    CHECK(cudaStreamEndCapture(stream,&graph));
    CHECK(cudaGraphInstantiate(&exec,graph,0));
    CHECK(cudaGraphLaunch(exec,stream));
    CHECK(cudaStreamSynchronize(stream));
    CHECK(cudaMemcpy(output.data(),y,n*m*sizeof(float),cudaMemcpyDeviceToHost));
    int bad=0,stale=0; float sample=float(k);
    for(float v:output) if(v!=float(k)){bad++; stale+=v==0;sample=v;}
    std::printf("DOT %s m=%d serial=%d spin=%d total=%d bad=%d stale=%d sample=%g\n",
        label,m,int(serial),spin,n*m,bad,stale,sample);
    CHECK(cudaGraphExecDestroy(exec));
    CHECK(cudaGraphDestroy(graph));
    CHECK(cudaStreamDestroy(stream));
    CHECK(cudaFree(mat)); CHECK(cudaFree(x)); CHECK(cudaFree(y));
    return bad;
}
#define CASE(T,kernel,fmt,rows) bad+=run<T>(#kernel,kernel,fmt,rows,m,serial,spin)
int main(int argc,char** argv) {
    int all=0;
    for(int m: {1,4}) for(bool serial: {true,false}) for(int spin: {0,2048}) {
        int bad=0;
        CASE(float,qsc_gemv_f32_1r_m4,QSC_FMT_F32,1);
        CASE(bf16_t,qsc_gemv_bf16_1r_m4,QSC_FMT_BF16,1);
        CASE(__half,qsc_gemv_f16_1r_m4,QSC_FMT_F16,1);
        CASE(float,qsc_gemv_f32_m4,QSC_FMT_F32,4);
        CASE(bf16_t,qsc_gemv_bf16_m4,QSC_FMT_BF16,4);
        CASE(__half,qsc_gemv_f16_m4,QSC_FMT_F16,4);
        if(serial && bad) return 1;
        all+=bad;
    }
    std::printf("TOTAL bad=%d\n",all);
    return argc>1 && all>0;
}
