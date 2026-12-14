// Compare production with a capped score grid and stable segmented selection.
#include "qwen4_qsa.cu"
#include "01-score.cuh"
#include "01-radix.cuh"
#include <algorithm>
#include <cmath>
#include <cstring>
#include <cstdio>
#include <cstdlib>
#include <random>
#include <vector>
#define OK(expr) do{auto e=(expr);if(e!=cudaSuccess){fprintf(stderr,"%d: %s\n",__LINE__,cudaGetErrorString(e));exit(1);}}while(0)

template<class T> T* device(const std::vector<T>& h){
    T* p=nullptr;
    OK(cudaMalloc(&p,h.size()*sizeof(T)));
    OK(cudaMemcpy(p,h.data(),h.size()*sizeof(T),cudaMemcpyHostToDevice));
    return p;
}
template<class T> std::vector<T> fetch(T* p,int count){
    std::vector<T> h(count);
    OK(cudaMemcpy(h.data(),p,h.size()*sizeof(T),cudaMemcpyDeviceToHost));
    return h;
}
int main(int argc,char**) {
    bool brief=argc>1;
    cudaDeviceProp prop{};
    OK(cudaGetDeviceProperties(&prop,0));
    int sms=prop.multiProcessorCount;
    printf("DEVICE %s sms %d threads_per_sm %d\n",prop.name,sms,prop.maxThreadsPerMultiProcessor);
    constexpr int ctx=131072, cap=ctx/4, rows=16, stride=2048+4;
    std::mt19937 rng(20260811);
    std::normal_distribution<float> normal;
    std::vector<bf16_t> q(rows*4*128);
    std::vector<uint8_t> k(cap*128);
    std::vector<__half> scales(cap);
    for(auto& x:q) x=__float2bfloat16(normal(rng));
    for(auto& x:k) x=(rng()%127)|(rng()&128);
    for(auto& x:scales) x=__float2half(std::exp2(normal(rng)-6.f));
    Q4QsaAttendArgs a{};
    a.idx_q_in=device(q);a.idx_k_pool=device(k);a.idx_k_pscale=device(scales);
    a.idx_nh=4;a.idx_hd=128;a.kpool=4;a.top_pools=512;a.sel_stride=stride;a.scores_stride=cap;
    a.pool_scores=device(std::vector<float>(cap*rows));
    a.sel_indices=device(std::vector<int>(stride*rows));
    a.sel_counts=device(std::vector<int>(rows));
    auto d_pos=device(std::vector<int>(1));
    a.d_pos=d_pos;
    cudaEvent_t beg,end;
    OK(cudaEventCreate(&beg));OK(cudaEventCreate(&end));
    for(int m:{1,4,8,16}) for(int len:{2048,2052,2063,8192,16384,32768,65536,131072}){
        if(brief && (m!=8 || (len!=2063 && len!=8192)))continue;
        a.m=m;
        a.start_pos=len-m;
        OK(cudaMemcpy(d_pos,&a.start_pos,sizeof(int),cudaMemcpyHostToDevice));
        auto time=[&](const char* tag,auto fn,auto kernel){
            cudaFuncAttributes attr{};
            OK(cudaFuncGetAttributes(&attr,kernel));
            printf("TIME %d %d %s regs %d smem %zu local %zu us",m,len,tag,attr.numRegs,attr.sharedSizeBytes,attr.localSizeBytes);
            if(!brief && len>=8192){
                for(int pass=0;pass<9;++pass){
                    OK(cudaEventRecord(beg));
                    for(int j=0;j<10;++j)fn();
                    OK(cudaEventRecord(end));OK(cudaEventSynchronize(end));
                    float ms;
                    OK(cudaEventElapsedTime(&ms,beg,end));
                    printf(" %.4f",ms*1000/10);
                }
            }
            printf("\n");
            fflush(stdout);
        };
        std::vector<float> ref;
        std::vector<int> counts;
        auto compare_score=[&](const char* tag,auto fn,auto kernel){
            OK(cudaMemset(a.pool_scores,0,cap*m*sizeof(float)));
            OK(cudaMemset(a.sel_counts,0,m*4));
            fn(); OK(cudaGetLastError());
            auto scores=fetch(a.pool_scores,cap*m);
            auto state=fetch(a.sel_counts,m);
            if (ref.empty()){ref=scores;counts=state;}
            if(memcmp(ref.data(),scores.data(),ref.size()*4)||counts!=state){
                for(size_t i=0;i<ref.size();i++)if(ref[i]!=scores[i]){
                    fprintf(stderr,"SCORE %s m=%d len=%d i=%zu ref=%.9g got=%.9g\n",tag,m,len,i,ref[i],scores[i]);break;
                }
                exit(2);
            }
            time(tag,fn,kernel);
        };
        compare_score("score_base",[&]{q4_qsa_indexer_score<<<dim3(cap/8,m),256>>>(a);},q4_qsa_indexer_score);
#define SCORE(T,L) compare_score("score" #T "x" #L,[&]{int ny=(m+T-1)/T;score<T><<<dim3((sms*L+ny-1)/ny,ny),256>>>(a);},score<T>)
        SCORE(1,1);SCORE(1,2);SCORE(1,4);SCORE(1,6);
        SCORE(2,1);SCORE(2,2);SCORE(2,4);
        SCORE(4,1);SCORE(4,2);
#undef SCORE
        for(int test:{0,1,2,3}){
            // Normal values, flat, many ties across warp boundaries, and adjacent FP32 keys.
            if(test && len!=2063 && len!=8192 && len!=131072)continue;
            if(test){
                for(auto& v:ref) {
                    if(test==1) v=0;
                    if(test==2) v=float(rng()%4);
                    if(test==3) v=1.f+float(rng()%2048)*0x1p-23f;
                }
                OK(cudaMemcpy(a.pool_scores,ref.data(),ref.size()*4,cudaMemcpyHostToDevice));
            }
            std::vector<int> expect(m*stride,-1),lengths(m,-1);
            for(int j=0;j<m;++j){
                int visible=(a.start_pos+j+1)/4;
                if(visible<=512) continue;
                std::vector<int> items(visible);
                for(int i=0;i<visible;i++) items[i]=i;
                auto const* s=ref.data()+j*cap;
                std::stable_sort(items.begin(),items.end(),[&](int x,int y){return s[x]>s[y];});
                items.resize(512);
                std::sort(items.begin(),items.end());
                int off=0;
                for(auto p:items) for(int i=0;i<4;i++) expect[j*stride+off++]=p*4+i;
                for(int p=visible*4;p<=a.start_pos+j;p++) expect[j*stride+off++]=p;
                lengths[j]=off;
            }
            auto verify=[&](const char* tag,auto fn,auto kernel){
                OK(cudaMemset(a.sel_indices,0xff,m*stride*4));
                OK(cudaMemset(a.sel_counts,0,m*4));
                fn();OK(cudaGetLastError());
                auto observed=fetch(a.sel_indices,m*stride);
                auto actual=fetch(a.sel_counts,m);
                if(expect!=observed || actual!=lengths){
                    fprintf(stderr,"SELECT %s m=%d len=%d test=%d\n",tag,m,len,test);
                    for(size_t i=0;i<observed.size();++i)if(expect[i]!=observed[i]){
                        fprintf(stderr,"i=%zu expected=%d observed=%d\n",i,expect[i],observed[i]);break;
                    }
                    exit(3);
                }
                if(test==0)time(tag,fn,kernel);
            };
            verify("top_base",[&]{q4_qsa_indexer_topk<<<m,256>>>(a);},q4_qsa_indexer_topk);
#define TOP(V,B) verify("top" #V "x" #B,[&]{top<V,B><<<m,256>>>(a);},top<V,B>)
            TOP(1,0);TOP(2,0);TOP(4,0);TOP(8,0);
            TOP(1,1);TOP(2,1);TOP(4,1);TOP(8,1);
#undef TOP
            printf("EXACT %d %d %d %d\n",m,len,test,m*stride);
        }
    }
    OK(cudaEventDestroy(beg));OK(cudaEventDestroy(end));
    OK(cudaFree((void*)a.idx_q_in));OK(cudaFree((void*)a.idx_k_pool));OK(cudaFree((void*)a.idx_k_pscale));
    OK(cudaFree(a.pool_scores));OK(cudaFree(a.sel_indices));OK(cudaFree(a.sel_counts));OK(cudaFree(d_pos));
    return 0;
}
