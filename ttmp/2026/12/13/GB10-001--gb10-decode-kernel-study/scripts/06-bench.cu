#include <cstdio>
#include <cstdlib>
#include <algorithm>
#include <vector>
#include <numeric>
#include <cmath>
#include <cstring>
#include "cu/inkling2_moe_sm120.cu"
#include "variants.cuh"

#define OK(x) do { auto e=(x); if(e!=cudaSuccess){fprintf(stderr,"%d %s\n",__LINE__,cudaGetErrorString(e));exit(1);} }while(0)
template<typename T> T *alloc(size_t n, T val=T{}){
    T *p; OK(cudaMalloc(&p,n*sizeof(T)));
    std::vector<T> v(n,val);
    OK(cudaMemcpy(p,v.data(),n*sizeof(T),cudaMemcpyHostToDevice));return p;
}
__global__ void init(uint32_t *p, int n){
    int i=blockIdx.x*blockDim.x+threadIdx.x;
    if(i<n){
        uint32_t z=i+1; z*=0x9e3779b9u; z^=z>>15; z*=0x85ebca6bu;
        p[i]=z^(z>>13);
    }
}
uint8_t *codes(int n){
    uint8_t *p;OK(cudaMalloc(&p,n));init<<<(n+1023)/1024,256>>>((uint32_t*)p,n/4);return p;
}
__global__ void stream_read(const uint4 *p, uint32_t *q, int n){
    unsigned x=0;for(int i=blockIdx.x*256+threadIdx.x;i<n;i+=gridDim.x*256){
        uint4 t=p[i]; x^=t.x^t.y^t.z^t.w;
    }
    q[blockIdx.x*256+threadIdx.x]=x;
}
template<class F> float time_us(F f,int n){
    cudaEvent_t b,e1; OK(cudaEventCreate(&b));OK(cudaEventCreate(&e1));
    OK(cudaEventRecord(b));for(int i=0;i<n;++i)f(i);
    OK(cudaEventRecord(e1));OK(cudaEventSynchronize(e1));float ms;
    OK(cudaEventElapsedTime(&ms,b,e1));OK(cudaEventDestroy(b));OK(cudaEventDestroy(e1));return ms*1000/n;
}
int main(){
    const int H=2304,I=1152,E=128,T=8,P=64;
    Ink2MoeNvfp4Args a{};
    a.hidden=H;a.inter=I;a.top_k=T;a.n_experts=E;a.gate_cap=4;a.up_cap=25;
    a.w13=codes(E*I*H);a.w13_scale=alloc<uint8_t>(E*I*H/8,0x38);
    a.w2=codes(E*I*H/2);a.w2_scale=alloc<uint8_t>(E*I*H/16,0x38);
    a.w13_amax=a.w2_amax=alloc<float>(E,1);a.w13_denom=a.w2_denom=alloc<float>(1,1);
    a.x_q=codes(8*H/2);a.x_scale=alloc<uint8_t>(8*H/16,0x38);a.x_amax=alloc<float>(8,1);
    a.weights=alloc<float>(P,0.125f);a.mid_bf16=alloc<bf16_t>(P*I);
    a.mid_q=alloc<uint8_t>(P*I/2);a.mid_scale=alloc<uint8_t>(P*I/16);
    a.mid_amax=alloc<float>(P);a.partials=alloc<float>(P*H);
    auto sink=alloc<uint32_t>(48*8*256);
    auto read=[&](int){stream_read<<<48*8,256>>>((const uint4*)a.w13,sink,E*I*H/16);};
    printf("stream_MB=%.3f GB/s",E*I*H/1e6);
    time_us(read,64);
    for(int j=0;j<5;j++)printf(" %.2f",E*I*H/1e3/time_us(read,16));puts("");
    for(int batches:{8,16,32,64}){
        // 1-token decode or 8-token verify with different expert overlap.
        a.tokens=batches==8?1:8;
        int pairs=a.tokens*T, count=pairs/batches, banks=E/batches;
        std::vector<int> ds(pairs);
        for(int j=0;j<batches;j++)for(int c=0;c<count;c++)ds[j*count+c]=c*batches+j;
        auto dp=alloc<int>(pairs);
        OK(cudaMemcpy(dp,ds.data(),pairs*4,cudaMemcpyHostToDevice));a.dst2src=dp;
        std::vector<int*> offsets(banks);
        for(int b=0;b<banks;b++){
            std::vector<int> v(E+17+batches);
            v[E+16]=batches;
            for(int j=0;j<batches;j++)v[E+17+j]=((b*batches+j)*37%E)|((j*count)<<10)|(count<<20);
            offsets[b]=alloc<int>(v.size());OK(cudaMemcpy(offsets[b],v.data(),v.size()*4,cudaMemcpyHostToDevice));
        }
        auto run=[&](int variant,int i){
            bool swap=variant&1, split=variant&4;
            a._pad=split?9:1; a.expert_offsets=offsets[i%banks];
            int groups=split?36:18;
            dim3 grid=swap?dim3(groups,pairs):dim3(pairs,groups);
#define LAUNCH(which) switch(variant&3){case 0:which<<<grid,128>>>(a);break;case 1:which##_locality<<<grid,128>>>(a);break;case 2:which##_direct<<<grid,128>>>(a);break;case 3:which##_direct_local<<<grid,128>>>(a);break;}
            LAUNCH(ink2_nvfp4_w13_m8)
            ink2_nvfp4_quant_mid<<<pairs,128>>>(a);
            LAUNCH(ink2_nvfp4_w2_m8)
        };
        std::vector<float> ref(pairs*H),result(pairs*H);
        std::vector<float> times[8];
        for(int v=0;v<8;v++){
            OK(cudaMemset(a.partials,0xff,pairs*H*4));OK(cudaMemset(a.mid_bf16,0xff,pairs*I*2));
            run(v,0);OK(cudaMemcpy(result.data(),a.partials,pairs*H*4,cudaMemcpyDeviceToHost));
            if(!v)ref=result;
            if(memcmp(ref.data(),result.data(),pairs*H*4)||!std::all_of(result.begin(),result.end(),[](float x){return std::isfinite(x);})||std::all_of(result.begin(),result.end(),[](float x){return x==0;})){
                printf("parity failure batches=%d v=%d\n",batches,v);return 2;
            }
        }
        for(int rep=0;rep<6;rep++)for(int j=0;j<8;j++){
            int v=rep%2?7-j:j;
            times[v].push_back(time_us([&](int i){run(v,i);},banks*2));
        }
        for(int v=0;v<8;v++){
            printf("batches=%d pairs=%d v=%d bit_equal=1 us",batches,pairs,v);
            for(float t:times[v])printf(" %.2f",t);
            auto &x=times[v];std::sort(x.begin(),x.end());float med=(x[2]+x[3])/2;
            printf(" median=%.2f GB/s=%.2f\n",med,batches*H*I*27./16/med/1000);
        }
    }
}
