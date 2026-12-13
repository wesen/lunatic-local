"""Reuse the production arithmetic. Change only grid order, tile size, or load path."""
from pathlib import Path
s = Path("cu/inkling2_moe_sm120.cu").read_text()
with open("variants.cuh","w") as out:
    for layer in ["w13","w2"]:
        name = "ink2_nvfp4_" + layer + "_m8"
        i = s.index("LF_KERNEL(" + name + ",")
        src = s[i:s.index("\n}",i)+2]
        for variant in ["locality", "direct", "direct_local"]:
            k = src.replace(name, name+"_"+variant)
            if "local" in variant:
                k = k.replace("blockIdx.x","blockIdx.z").replace("blockIdx.y","blockIdx.x").replace("blockIdx.z","blockIdx.y")
            if "direct" in variant:
                k = k.replace("if (repacked && k64_steps > 0)", "if (false)")
                k = k.replace("const bool repacked = (a._pad & 1) != 0;", "constexpr bool repacked = true;")
                k = k.replace("const int K = a.hidden;", "constexpr int K = 2304;").replace("const int K = a.inter;", "constexpr int K = 1152;")
                k = k.replace("for (int ks = 0;", "\n#pragma unroll 3\n        for (int ks = 0;")
            print(k,file=out)
