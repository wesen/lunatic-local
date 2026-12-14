// Standalone GB10 comparison. All arithmetic (including the reduction tree) comes from the real source.
#include <stdio.h>
#include <algorithm>
#include <vector>
#include <numeric>
#include <random>
#include "inkling2_norm_res.cu"
#include "group.cuh"
#define CHECK(expr) do { auto e_=(expr);if(e_!=cudaSuccess){fprintf(stderr,"%d: %s\n",__LINE__,cudaGetErrorString(e_));exit(1);} }while(0)

std::mt19937 rng(2409);
template<typename T> T* alloc(size_t n,bool random=true){
    T* r;
    std::vector<T> h(n);
    if(random){
        for(T& x:h){
            if constexpr(std::is_same_v<T,uint8_t>) x=(rng()%0x40)|((rng()&1)<<7);
            else if constexpr(std::is_same_v<T,uint32_t>) x=0;
            else x=T((int(rng()%2049)-1024)/1024.f);
        }
    }
    CHECK(cudaMalloc(&r,n*sizeof(T)));
    CHECK(cudaMemcpy(r,h.data(),n*sizeof(T),cudaMemcpyHostToDevice));
    return r;
}

void run(const Ink2CtrlClusterFp8Args& a,int m) {
    dim3 grid(a.tokens,144,a.n_mods);
    if(m==0) ink2_ctrl_up_rows8_fp8<<<grid,256>>>(a);
    if(m==1) ink2_ctrl_up_rows8_fp8<<<dim3(1,36,a.n_mods),256>>>(a);
    if(m==2) gb_ctrl_2<<<dim3(a.tokens,72,a.n_mods),256>>>(a);
    if(m==4) gb_ctrl_4<<<dim3(a.tokens,36,a.n_mods),256>>>(a);
}

int main() {
    constexpr int H=2304,R=64,T=16;
    Ink2CtrlClusterFp8Args a{};
    a.hidden=H; a.rank=R; a.norm_eps=1e-6f;
    a.scratch_hs=alloc<bf16_t>(T*R*3);
    a.ctrl_outs=alloc<float>(T*H*3,false);
    a.ctrs=alloc<uint32_t>(256*257,false);
    for(int i=0;i<3;++i){
        a.dests[i]=alloc<float>(T*H);
        a.msgs[i]=alloc<float>(T*H);
        a.gf_codes[i]=alloc<uint8_t>(2*H*R);
        a.gf_scales[i]=alloc<float>(2*H);
        a.norm_ws[i]=alloc<bf16_t>(H);
        a.norm_outs[i]=alloc<bf16_t>(T*H,false);
    }
    cudaEvent_t start,end;
    CHECK(cudaEventCreate(&start));
    CHECK(cudaEventCreate(&end));
    int errors=0;
    for(int mods : {1,3})for(int t: {1,2,3,4,5,6,7,8,12,16}){
        a.n_mods=mods; a.tokens=t;
        std::vector<int> modes={0,1,2,4};
        std::vector<uint16_t> ref,current(mods*t*H);
        std::vector<float> ref32,f32(mods*t*H);
        for(int m:modes){
            for(int i=0;i<mods;++i) CHECK(cudaMemset(a.norm_outs[i],0xff,t*H*2));
            CHECK(cudaMemset(a.ctrl_outs,0xff,mods*t*H*4));
            run(a,m);
            CHECK(cudaGetLastError());
            for(int i=0;i<mods;++i) CHECK(cudaMemcpy(current.data()+i*t*H,a.norm_outs[i],t*H*2,cudaMemcpyDeviceToHost));
            CHECK(cudaMemcpy(f32.data(),a.ctrl_outs,f32.size()*4,cudaMemcpyDeviceToHost));
            if(!m) {ref=current; ref32=f32;}
            int err=0,err32=0;
            for(size_t j=0;j<ref.size();++j){
                err+=current[j]!=ref[j]||current[j]==0xffff;
                err32+=f32[j]!=ref32[j];
            }
            if(m!=1)errors+=err+err32;
            printf("CHECK %d %d %d %d %d %zu\n",mods,t,m,err32,err,ref.size());
        }
        // Timings are for warm weights. Use all natural widths seen by the graph,
        // reverse pass order on each repeat, and amortize timer resolution over 128 calls.
        for(int pass=0;pass<4;++pass) {
            for(int m:modes){
                run(a,m);
                CHECK(cudaEventRecord(start));
                for(int rep=0;rep<128;++rep)run(a,m);
                CHECK(cudaEventRecord(end));
                CHECK(cudaEventSynchronize(end));
                float elapsed;
                CHECK(cudaEventElapsedTime(&elapsed,start,end));
                printf("US %d %d %d %d %.6f\n",mods,t,m,pass,elapsed*1000/128);
            }
            std::reverse(modes.begin(),modes.end());
        }
        fflush(stdout);
    }
    printf("Grouped mismatches %d\n",errors);
    return errors!=0;
}
