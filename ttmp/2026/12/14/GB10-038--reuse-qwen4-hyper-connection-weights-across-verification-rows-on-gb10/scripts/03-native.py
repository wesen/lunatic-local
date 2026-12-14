"""Generate a controlled before/after binary from the pre-change function and the final CUDA file."""
from pathlib import Path
import sys
here=Path(__file__).resolve().parent
base=Path(sys.argv[1])/"crates/cuda/cu/qwen4_hc_ple.cu"
text=base.read_text()
before=text[text.index("// 3c. FP8 HC down"):text.index("// 4. HC Gate-Mix")]
assert before.count("q4_hc_down_m1_fp8")==1
s=(here/"01-bench.cu").read_text().replace('#include "01-tile.cuh"',before.replace("q4_hc_down_m1_fp8","before"))
a=s.index("    if constexpr(U==0)")
b=s.index("\n}",a)
s=s[:a]+"""    if constexpr(U==0) before<<<grid,128>>>(a);
    if constexpr(U==1) q4_hc_down_m1_fp8<<<grid,128>>>(a);
    if constexpr(U==2) q4_hc_down_4x2_fp8<<<grid,128>>>(a);"""+s[b:]
a=s.index("#define TEST")
b=s.index("    OK(cudaEventDestroy",a)
s=s[:a]+"""        for(int pass:{0,1}){
            auto old=[&](){check("base",run<1,1,0>,before,pass);};
            auto trial=[&](){
                if (m==8 || m==16) check("tile",run<4,2,2>,q4_hc_down_4x2_fp8,pass);
                else check("single",run<1,1,1>,q4_hc_down_m1_fp8,pass);
            };
            if(pass==0){old();trial();}else{trial();old();}
        }
    }
"""+s[b:]
s=s.replace("for(int m:{4,8,16})","for(int m:{1,4,8,16})")
print(s,end="")
