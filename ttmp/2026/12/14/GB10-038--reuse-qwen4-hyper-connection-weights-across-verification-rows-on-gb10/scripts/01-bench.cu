// Match the 80 injection layers + final no-injection mix of GB10-028.
#include "qwen4_hc_ple.cu"
#include "01-tile.cuh"
#include <algorithm>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <vector>

#define OK(expr) do { auto e=(expr); if(e!=cudaSuccess){fprintf(stderr,"%d: %s\n",__LINE__,cudaGetErrorString(e)); exit(1);} }while(0)

template<class T> T* device(const std::vector<T>& h) {
    T* p=nullptr;
    OK(cudaMalloc(&p,h.size()*sizeof(T)));
    OK(cudaMemcpy(p,h.data(),h.size()*sizeof(T),cudaMemcpyHostToDevice));
    return p;
}

template<int T, int R, int U> void run(Q4HcMixArgs a) {
    int n=a.has_inject?260:256;
    dim3 grid((n+4*R-1)/(4*R),2,a.m/T);
    if constexpr(U==0) q4_hc_down_m1_fp8<<<grid,128>>>(a);
    else tile<T,R,U><<<grid,128>>>(a);
}
int main() {
    constexpr int taps=81,k=8192,n=260,mmax=16;
    std::mt19937 rng(20260811);
    std::normal_distribution<float> norm;
    std::vector<bf16_t> x(k*mmax*taps);
    for(auto& t:x) t=__float2bfloat16(norm(rng));
    std::vector<uint8_t> w(n*k*taps);
    for(auto& v:w) v=(rng()%127) | (rng()&128);
    std::vector<float> scales(n*taps);
    for(auto& v:scales) v=std::exp2(-8.f+norm(rng));
    auto dx=device(x);
    auto dw=device(w);
    auto ds=device(scales);
    std::vector<unsigned> ref, out;
    float* dy=nullptr;
    OK(cudaMalloc(&dy,taps*2*n*mmax*sizeof(float)));
    cudaEvent_t begin,end;
    OK(cudaEventCreate(&begin)); OK(cudaEventCreate(&end));
    for(int hot:{1,0}) for(int m:{4,8,16}) {
        out.resize((80*n+256)*m*2);
        Q4HcMixArgs args[taps]{};
        for(int i=0;i<taps;i++){
            auto& a=args[i];
            int j=hot?0:i;
            a.xn_bf16=dx+j*k*mmax;
            a.w_down_codes=dw+j*n*k;
            a.w_down_scales=(const uint8_t*)(ds+j*n);
            a.part_buf=dy+i*2*m*n;
            a.m=m; a.lr=256; a.hc=4; a.hidden=2048; a.has_inject=(i<80);
        }
        auto check=[&](const char* tag,auto fn,auto kernel,int pass) {
            cudaFuncAttributes attr{};
            OK(cudaFuncGetAttributes(&attr,kernel));
            OK(cudaMemset(dy,0xff,out.size()*4));
            for(auto a:args)fn(a);
            OK(cudaGetLastError());
            OK(cudaMemcpy(out.data(),dy,out.size()*4,cudaMemcpyDeviceToHost));
            if(!pass&&tag[0]=='b')ref=out;
            int neq=0;
            for(size_t i=0;i<out.size();i++){
                if((out[i]&0x7f800000u)==0x7f800000u || ref[i]!=out[i])neq++;
            }
            if(neq){printf("MISMATCH %d %s %d\n",m,tag,neq);exit(2);}
            std::vector<float> time;
            for(int j=0;j<9;j++){
                OK(cudaEventRecord(begin));
                for(auto a:args)fn(a);
                OK(cudaEventRecord(end)); OK(cudaEventSynchronize(end));
                float dt;
                OK(cudaEventElapsedTime(&dt,begin,end));
                time.push_back(dt*1000);
            }
            printf("TILE %s %d %s %d reg %d local %zu exact %zu us",hot?"hot":"stream",m,tag,pass,
                   attr.numRegs,attr.localSizeBytes,out.size());
            for(auto dt:time)printf(" %.3f",dt);
            printf("\n");fflush(stdout);
        };
#define TEST(T,R,U) check(#T "x" #R "u" #U,run<T,R,U>,tile<T,R,U>,pass)
#define BASE check("base",run<1,1,0>,q4_hc_down_m1_fp8,pass)
        for(int pass:{0,1}){
            if(pass==0){
                BASE;
                TEST(1,1,1);TEST(2,1,1);TEST(2,1,2);TEST(4,1,1);TEST(4,1,2);
                TEST(1,2,1);TEST(2,2,1);TEST(2,2,2);TEST(4,2,1);
            }else{
                TEST(4,2,1);TEST(2,2,2);TEST(2,2,1);TEST(1,2,1);
                TEST(4,1,2);TEST(4,1,1);TEST(2,1,2);TEST(2,1,1);TEST(1,1,1);
                BASE;
            }
        }
    }
    OK(cudaEventDestroy(begin));OK(cudaEventDestroy(end));
    OK(cudaFree(dx));OK(cudaFree(ds));OK(cudaFree(dw));OK(cudaFree(dy));
    return 0;
}
