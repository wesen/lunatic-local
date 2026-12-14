// Compare the production launch and SIMT geometries at the same positions.
// Stochastic inputs are generated once with an explicit seed. Timing excludes host copies.
#include "qwen4_dflash2.cu"
#include "01-split.cuh"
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

int main() {
    constexpr int nh=16,nkv=2,count=8,win=2048,hd=128,elts=nh*count*hd;
    std::mt19937 rng(20260811);
    std::normal_distribution<float> normal;
    auto random_vec=[&](size_t n){
        std::vector<bf16_t> v(n);
        for(auto& x:v)x=__float2bfloat16(normal(rng));
        return v;
    };
    auto q=random_vec(elts), k=random_vec(win*nkv*hd), v=random_vec(win*nkv*hd);
    auto kn=random_vec(count*nkv*hd),vn=random_vec(count*nkv*hd);
    std::vector<bf16_t> out(elts),ref(elts);
    Q4Df2AttnArgs args{};
    args.q_raw=device(q);args.k_ring=device(k);args.v_ring=device(v);
    args.k_noise=device(kn);args.v_noise=device(vn);args.out_bf16=device(out);
    args.nh=nh;args.nkv=nkv;args.hd=hd;args.win=win;args.count=count;args.causal=1;
    cudaEvent_t ev0,ev1;
    OK(cudaEventCreate(&ev0));OK(cudaEventCreate(&ev1));
    // First query, public prompt, half window, final query before wrap, wrap, long context.
    for(int pos:{0,150,1024,2047,2048,8192+150}){
        args.pos_offset=pos;
        std::vector<double> gold(elts);
        for (int t=0;t<count;t++)for(int h=0;h<nh;h++){
            int kh=h/(nh/nkv),dst=(t*nh+h)*hd;
            int first=std::max(0,pos+t+1-win);
            double denom=0;
            for(int s=first;s<=pos+t;s++){
                auto& ks=s>=pos?kn:k;
                auto& vs=s>=pos?vn:v;
                int idx=((s>=pos?s-pos:s%win)*nkv+kh)*hd;
                double d=0;
                for(int j=0;j<hd;j++)d+=double(float(q[dst+j]))*float(ks[idx+j]);
                double weight=std::exp(d/std::sqrt(double(hd)));
                denom+=weight;
                for(int j=0;j<hd;j++)gold[dst+j]+=weight*float(vs[idx+j]);
            }
            for(int j=0;j<hd;j++)gold[dst+j]/=denom;
        }
        auto check=[&](const char* tag,auto fn,auto kernel){
            cudaFuncAttributes a{};
            OK(cudaFuncGetAttributes(&a,kernel));
            fn();OK(cudaGetLastError());
            OK(cudaMemcpy(out.data(),args.out_bf16,elts*2,cudaMemcpyDeviceToHost));
            if(tag[0]=='b')ref=out;
            double mx=0,ss=0;
            int unequal=0;
            for(int i=0;i<elts;i++){
                double d=std::abs(float(out[i])-gold[i]);
                if(!std::isfinite(d))exit(2);
                mx=std::max(mx,d);ss+=d*d;
                unequal+=(float(ref[i])!=float(out[i]));
            }
            std::vector<float> time;
            for(int r=0;r<9;r++){
                OK(cudaEventRecord(ev0));
                for(int j=0;j<32;j++)fn();
                OK(cudaEventRecord(ev1));OK(cudaEventSynchronize(ev1));
                float dt;
                OK(cudaEventElapsedTime(&dt,ev0,ev1));time.push_back(dt*1000/32);
            }
            std::sort(time.begin(),time.end());
            printf("ATTN %d %s reg %d smem %zu local %zu maxerr %.9g rmse %.9g unequal %d us %.4f sorted",
                   pos,tag,a.numRegs,a.sharedSizeBytes,a.localSizeBytes,mx,std::sqrt(ss/elts),unequal,time[4]);
            for(auto x:time)printf(" %.3f",x);
            printf("\n");fflush(stdout);
        };
        check("base",[&]{q4_df2_attn_ring<<<dim3(nkv,count),32*(nh/nkv)>>>(args);},q4_df2_attn_ring);
#define TEST(L,G) check(#L "x" #G,[&]{split_attention<L,G><<<dim3(nh,count),L*G>>>(args);},split_attention<L,G>)
        TEST(32,4);TEST(32,8);TEST(32,16);
        TEST(16,8);TEST(16,16);TEST(16,32);
        TEST(8,16);TEST(8,32);
#undef TEST
    }
    OK(cudaEventDestroy(ev0));OK(cudaEventDestroy(ev1));
    OK(cudaFree((void*)args.q_raw));OK(cudaFree(args.k_ring));OK(cudaFree(args.v_ring));
    OK(cudaFree(args.k_noise));OK(cudaFree(args.v_noise));OK(cudaFree(args.out_bf16));
}
