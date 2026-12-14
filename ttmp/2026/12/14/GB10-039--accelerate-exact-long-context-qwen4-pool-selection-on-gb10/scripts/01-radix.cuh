// Test parallel radix pivots followed by a stable warp segment scan.
template<int V, bool group>
__global__ void top(const __grid_constant__ Q4QsaAttendArgs a) {
    __shared__ unsigned hist[256], selected, remaining, done;
    __shared__ uint2 warps[8];
    lf_pdl_wait();
    int m=blockIdx.x;
    int pos=(a.d_pos ? a.d_pos[0] : a.start_pos)+m;
    int n=(pos+1)/a.kpool;
    int tid=threadIdx.x, wid=tid>>5, lane=tid&31;
    if(n<=a.top_pools) {
        if (!tid) a.sel_counts[m]=-1;
        lf_pdl_launch();
        return;
    }
    constexpr unsigned all=0xffffffffu;
    auto sc=a.pool_scores+(int64_t)m*a.scores_stride;
    unsigned target=a.top_pools, rank=target, prefix=0, mask=0;
    for(int shift=24;shift>=0;shift-=8) {
        hist[tid]=0;
        __syncthreads();
        for(int p=tid;p<n;p+=256){
            unsigned k=lf_f32_mono_key(sc[p]);
            if ((k&mask)==prefix){
                unsigned b=(k>>shift)&255u;
                if constexpr(group) {
                    unsigned same=__match_any_sync(__activemask(),b);
                    if (lane==__ffs(same)-1) atomicAdd(&hist[b],(unsigned)__popc(same));
                }else{
                    atomicAdd(&hist[b],1u);
                }
            }
        }
        __syncthreads();
        unsigned c=hist[255-tid], through=c;
#pragma unroll
        for(int off=1;off<32;off*=2){
            unsigned delta=__shfl_up_sync(all,through,off);
            if(lane>=off) through+=delta;
        }
        if(lane==31) warps[wid].x=through;
        __syncthreads();
#pragma unroll
        for(int i=0;i<7;i++) if(i<wid) through+=warps[i].x;
        if(through-c<rank && rank<=through) {
            selected=prefix|((255u-tid)<<shift);
            remaining=rank-(through-c);
            done=(through==rank);
        }
        __syncthreads();
        prefix=selected;
        rank=remaining;
        mask|=255u<<shift;
        // Every score with this prefix is wanted. Lower bits can no
        // longer change membership, including exact prefix-key ties.
        if(done) break;
    }
    const unsigned before=(1u<<lane)-1u;
    int* dst=a.sel_indices+(int64_t)m*a.sel_stride;
    unsigned gt=0, eq=0;
    for(int base=0;base<n && gt+min(eq,rank)<target;base+=256*V){
        int start=base+wid*32*V;
        unsigned above[V],same[V];
        unsigned count_a=0,count_e=0;
#pragma unroll
        for(int i=0;i<V;++i) {
            int p=start+i*32+lane;
            unsigned k=p<n?lf_f32_mono_key(sc[p]):0u;
            above[i]=__ballot_sync(all,p<n && k>prefix);
            same[i]=__ballot_sync(all,p<n && k==prefix);
            count_a+=__popc(above[i]);
            count_e+=__popc(same[i]);
        }
        if(!lane) warps[wid]=make_uint2(count_a,count_e);
        __syncthreads();
        unsigned g=gt,e=eq;
#pragma unroll
        for(int i=0;i<8;++i){
            uint2 w=warps[i];
            if(i<wid){g+=w.x;e+=w.y;}
            gt+=w.x;
            eq+=w.y;
        }
        __syncthreads();
#pragma unroll
        for(int i=0;i<V;++i){
            int p=start+i*32+lane;
            unsigned erank=e+__popc(same[i]&before);
            unsigned idx=g+__popc(above[i]&before)+min(erank,rank);
            unsigned bit=1u<<lane;
            if((above[i]&bit) || ((same[i]&bit) && erank<rank)) {
                reinterpret_cast<int4*>(dst)[idx]=make_int4(p*4,p*4+1,p*4+2,p*4+3);
            }
            g+=__popc(above[i]);
            e+=__popc(same[i]);
        }
    }
    if(!tid) {
        int len=target*4;
        for(int t=n*4;t<=pos;t++) dst[len++]=t;
        a.sel_counts[m]=len;
    }
    lf_pdl_launch();
}
