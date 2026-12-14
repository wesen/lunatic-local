#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$1"; test -f .probe-root
date -u
python3 - "$here" <<'PY'
from pathlib import Path
import sys
d=Path(sys.argv[1])
s=(d/'02-vector.cuh').read_text()
s=s.replace('int G, int Q','int G, int Q, int U').replace('    for (int p =', '#pragma unroll U\n    for (int p =')
(d/'03-unroll.cuh').write_text(s)
s=(d/'02-bench.cu').read_text().replace('02-vector.cuh','03-unroll.cuh')
s=s[:s.index('#define VEC')] + r'''#define VEC(G,Q,U) check("v" #G "x" #Q "u" #U,[&]{vec_attention<G,Q,U><<<dim3(nh/Q,count),G*16>>>(args);},vec_attention<G,Q,U>)
        VEC(32,2,1);VEC(32,2,2);VEC(32,2,4);
        VEC(16,2,1);VEC(16,2,2);VEC(16,2,4);
        VEC(32,1,1);VEC(32,1,2);VEC(32,1,4);
''' + s[s.index('#undef VEC'):]
(d/'03-bench.cu').write_text(s)
PY
sha256sum crates/cuda/cu/qwen4_dflash2.cu "$here"/0{2,3}-*.{cu,cuh}
nv=/usr/local/cuda/bin/nvcc
"$nv" -arch=sm_121a -std=c++17 -O3 -Icrates/cuda/cu -diag-suppress 177 "$here/03-bench.cu" -o "$here/bench3"
"$here/bench3"
date -u
