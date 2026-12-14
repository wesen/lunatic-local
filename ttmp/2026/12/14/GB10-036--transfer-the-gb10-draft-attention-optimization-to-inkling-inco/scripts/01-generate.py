#!/usr/bin/env python3
"""Retarget the GB10-029 harness at the exact Inkling shape and preserve its Qwen4 control."""
from hashlib import sha256
from pathlib import Path
import subprocess

here=Path(__file__).resolve().parent
base=Path("ttmp/2026/12/14/GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10/scripts")
bench=(base/"01-bench.cu").read_text()
vec=(base/"02-vector.cuh").read_text()
old=subprocess.check_output(["git","show","f93ca08:crates/cuda/cu/qwen4_dflash2.cu"],text=True)
old=old[old.index("LF_KERNEL(q4_df2_attn_ring_g8,"):]
old=old[:old.index("\n}\n")+3].replace("ring_g8","ring_old")
for x in [bench,vec,old]:
    print("SOURCE",sha256(x.encode()).hexdigest())

def change(s,pairs):
    for a,b in pairs:
        assert s.count(a)==1,(a,s.count(a))
        s=s.replace(a,b)
    return s

vec=change(vec,[
    ("Qwen4 16:2:128, causal","Inco 32:8:128, noncausal"),
    ("kh = h / 8","kh = h / 4"),
    ("end = ctx + t + 1","end = ctx + a.count"),
    ("+ t) * 16 + h","+ t) * 32 + h"),
    ("(row * 2 + kh)","(row * 8 + kh)"),
    ("    for (int p = first + i;","#pragma unroll 4\n    for (int p = first + i;")])
i,j=bench.index("#define TEST"),bench.index("#undef TEST")
bench=bench[:i]+r'''        if constexpr (causal) {
            check("old",[&]{q4_df2_attn_ring_old<<<dim3(nh/2,count),256>>>(args);},q4_df2_attn_ring_old);
            auto prev=out;
            check("pair",[&]{q4_df2_attn_ring_g8<<<dim3(nh/2,count),256>>>(args);},q4_df2_attn_ring_g8);
            for(int j=0;j<elts;j++) if(float(prev[j])!=float(out[j])) return 5;
            printf("SAME_QWEN %d %d\n",pos,elts);
        } else {
            check("pair",[&]{q4_df2_attn_ring_g4<<<dim3(nh/2,count),256>>>(args);},q4_df2_attn_ring_g4);
#define VEC(G,Q) check("v" #G "x" #Q,[&]{vec_attention<G,Q><<<dim3(nh/Q,count),G*16>>>(args);},vec_attention<G,Q>)
            VEC(8,1); VEC(16,1); VEC(32,1);
            VEC(8,2); VEC(16,2); VEC(32,2);
            VEC(8,4); VEC(16,4);
#undef VEC
        }
'''+bench[j+len("#undef TEST"):]
bench=change(bench,[
    ('#include "01-split.cuh"',vec+"\n"+old),
    ('int main() {','template<bool causal> int bench() {\n    printf("CASE %s\\n",causal?"qwen4":"inco");'),
    ('nh=16,nkv=2','nh=causal?16:32,nkv=causal?2:8'),
    ('args.causal=1;', 'args.causal=causal;'),
    ('s<=pos+t;', 's<pos+(causal?t+1:count);')])
bench=bench.rstrip()
assert bench.endswith("}")
bench=bench[:-1]+"""    return 0;
}
int main() {return bench<true>() || bench<false>();}
"""
p=here/".generated/01-bench.cu"
p.parent.mkdir(exist_ok=True)
p.write_text(bench)
print("HARNESS",sha256(p.read_bytes()).hexdigest(),len(bench))
