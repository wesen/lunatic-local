// Stress test for >8 hits per expert. Requires exactly two adjacent descriptors
// per expert. Uses the real packed W2 layout and activation scale convention.
#include "cu/inkling2_moe_sm120.cu"
LF_KERNEL(pair_w2, Ink2MoeNvfp4Args) {
    const uint32_t *desc=(const uint32_t *)(a.expert_offsets+a.n_experts+16);
    const int bi=blockIdx.x*2;
    if (bi>=desc[0]) return;
    int lane=threadIdx.x%32, g=lane/4, t=lane%4;
    int row=(blockIdx.y*4+threadIdx.x/32)*16;
    int eid=desc[1+bi]&1023;
    constexpr int K=1152,H=2304;
    const uint8_t *w=a.w2+(int64_t)eid*H*K/2;
    const uint8_t *sc=a.w2_scale+(int64_t)eid*H*K/16;
    int base[2], count[2], pid[2];
    float d[2][4]={};
#pragma unroll
    for(int b=0;b<2;++b){
        unsigned pk=desc[1+bi+b];
        base[b]=(pk>>10)&1023;
        count[b]=pk>>20;
        pid[b]=g<count[b]?a.dst2src[base[b]+g]:0;
    }
#pragma unroll 3
    for(int k=0;k<K/64;++k){
        uint32_t ra[4],sa;
        ink2_load_nvfp4_w_mma(ra,sa,w,sc,row,k,K/64,K,lane,g,t,8*(lane&1)+g,true);
#pragma unroll
        for(int b=0;b<2;++b){
            uint32_t rb[2]={},sb=0;
            if(g<count[b]){
                const uint8_t *x=a.mid_q+pid[b]*K/2+k*32+t*4;
                rb[0]=*(const uint32_t*)x;
                rb[1]=*(const uint32_t*)(x+16);
                sb=*(const uint32_t*)(a.mid_scale+pid[b]*K/16+k*4);
            }
            ink2_mma_nvfp4_m16n8k64(d[b],ra,rb,sa,sb);
        }
    }
    float rcp=1.f/(1536.f*__ldg(a.w2_denom));
#pragma unroll
    for(int b=0;b<2;++b){
#pragma unroll
        for(int j=0;j<2;++j){
            if(2*t+j<count[b]){
                int p=a.dst2src[base[b]+2*t+j];
                float factor=a.mid_amax[p]*__ldg(a.w2_amax+eid)*rcp;
                a.partials[p*H+row+g]=lf_rbf(d[b][j])*factor;
                a.partials[p*H+row+g+8]=lf_rbf(d[b][j+2])*factor;
            }
        }
    }
}
#include "helpers.cuh"
int main(){
    constexpr int E=128,H=2304,I=1152,T=8;
    Ink2MoeNvfp4Args a{};
    a.n_experts=E; a.hidden=H; a.inter=I; a.top_k=T; a._pad=1;
    a.w2=codes(E*H*I/2); a.w2_scale=alloc<uint8_t>(E*H*I/16,0x38);
    a.w2_amax=alloc<float>(E,1); a.w2_denom=alloc<float>(1,1);
    a.mid_q=codes(16*T*I/2);a.mid_scale=alloc<uint8_t>(16*T*I/16,0x38);
    a.mid_amax=alloc<float>(16*T,1);a.partials=alloc<float>(16*T*H);
    for(int width:{9,12,16}){
        a.tokens=width;
        int P=width*T;
        std::vector<int> index(P);
        for(int i=0;i<P;i++)index[i]=i%width*T+i/width;
        auto idx=alloc<int>(P);
        OK(cudaMemcpy(idx,index.data(),P*4,cudaMemcpyHostToDevice)); a.dst2src=idx;
        std::vector<int*> banks(E/T);
        for(int b=0;b<E/T;b++){
            std::vector<int> v(E+17+2*T);
            v[E+16]=2*T;
            for(int j=0;j<2*T;j++){
                int eid=((b*T+j/2)*37)%E;
                v[E+17+j]=eid|((j/2*width+8*(j%2))<<10)|((j%2?width-8:8)<<20);
            }
            banks[b]=alloc<int>(v.size());
            OK(cudaMemcpy(banks[b],v.data(),v.size()*4,cudaMemcpyHostToDevice));
        }
        auto run=[&](int variant,int i){
            a.expert_offsets=banks[i%(E/T)];
            if(variant==0)ink2_nvfp4_w2_m8<<<dim3(P,H/128),128>>>(a);
            if(variant==1)pair_w2<<<dim3(P/2,H/64),128>>>(a);
            if(variant==2)ink2_nvfp4_w2_m8<<<dim3(2*T,H/128),128>>>(a);
        };
        std::vector<float> ref(P*H), result(P*H);
        for(int i=0;i<E/T;i++)for(int v=0;v<3;v++){
            OK(cudaMemset(a.partials,0xff,P*H*4));
            run(v,i);
            OK(cudaMemcpy(result.data(),a.partials,P*H*4,cudaMemcpyDeviceToHost));
            if(v==0)ref=result;
            if(memcmp(ref.data(),result.data(),P*H*4)||!std::all_of(result.begin(),result.end(),[](float x){return std::isfinite(x);}))return 2;
        }
        for(int rep=0;rep<6;rep++)for(int j=0;j<3;j++){
            int v=rep%2?2-j:j;
            float us=time_us([&](int i){run(v,i);},4*E/T);
            printf("width=%d variant=%d us=%.3f equal=1\n",width,v,us);
        }
    }
}
