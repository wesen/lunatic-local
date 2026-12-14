"""Screen only the stripe unroll divisor on the shared single-token mapping."""
from pathlib import Path
import subprocess,sys
here=Path(__file__).resolve().parent
src=(Path(sys.argv[2])/"crates/cuda/cu/qwen4_hc_ple.cu").read_text()
s=subprocess.check_output([sys.executable,str(here/"03-native.py"),sys.argv[1]],text=True)
body=src[src.index("// 3c. Each warp computes"):src.index("LF_KERNEL(q4_hc_down_m1_fp8")]
assert body.count("#pragma unroll 1")==1
test=body.replace("int T, int R","int T, int R, int U").replace("q4_hc_down_rows","probe_rows").replace("#pragma unroll 1","#pragma unroll U")
arms=[1,2,4,8]
for u in arms:
    test+=f"LF_KERNEL(probe{u}, Q4HcMixArgs) {{ probe_rows<1,1,{u}>(a); }}\n"
s=s.replace('#include "qwen4_hc_ple.cu"','#include "qwen4_hc_ple.cu"\n'+test)
a=s.index("    if constexpr(U==1)")
b=s.index("\n}",a)
s=s[:a]+"\n".join(f"    if constexpr(U=={u}) probe{u}<<<grid,128>>>(a);" for u in arms)+s[b:]
a=s.index("        for(int pass:{0,1})")
b=s.index("    OK(cudaEventDestroy",a)
def run(u):return f'check("u{u}",run<1,1,{u}>,probe{u},pass);\n'
c='check("base",run<1,1,0>,before,pass);\n'
s=s[:a]+"for(int pass:{0,1}){if(!pass){"+c+"".join(map(run,arms))+"}else{"+"".join(map(run,reversed(arms)))+c+"}}}\n"+s[b:]
print(s.replace("for(int m:{1,4,8,16})","for(int m:{1,4})"),end="")
