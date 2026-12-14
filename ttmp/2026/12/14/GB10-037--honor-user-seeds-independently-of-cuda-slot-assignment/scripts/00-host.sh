#!/bin/bash
# Compile both admission expressions and the exact parameter types without loading CUDA.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
prog="$here/.admission-test"
test ! -e "$prog"
rustc +1.90.0 --version
sha256sum crates/serve/src/lib.rs crates/cuda/src/runner.rs crates/model/src/sample.rs
python3 - <<'PY' | rustc +1.90.0 --edition=2021 --test --cfg 'feature="cuda"' - -o "$prog"
from pathlib import Path
import subprocess
before=subprocess.check_output(["git","show","6e08dfd:crates/serve/src/lib.rs"],text=True)
after=Path("crates/serve/src/lib.rs").read_text()
def section(text,left,right):
    i=text.index(left)
    return text[i:text.index(right,i+len(left))]
print(section(Path("crates/model/src/sample.rs").read_text(),"pub struct SampleCfg {","\n}")+"\n}")
print("mod cuda {")
print(section(Path("crates/cuda/src/runner.rs").read_text(),"pub struct CudaSampleCfg {","\n}")+"\n}}")
print(section(after,"fn cuda_sample(","pub enum CudaGraph {").rsplit('#[cfg(feature = "cuda")]',1)[0])
print('struct Request { sample: Option<(SampleCfg, u64)> }')
for name,body in (("old",before),("new",after)):
    print(f'fn {name}(to_admit: &[(usize,Request)]) -> Vec<Option<(cuda::CudaSampleCfg,u64)>> {{')
    print(section(body,"let admit_samples:","let prefill_res ="))
    print("admit_samples }")
print("""
#[test]
fn admission_matrix(){
    let cfg=|| SampleCfg {temp:0.6,top_k:20,top_p:0.95,min_p:0.0,presence_penalty:1.0};
    for seed in [0u64,37,u64::MAX]{
        for order in [&[0usize,1][..],&[1,0],&[0],&[1]]{
            let rows: Vec<_>=order.iter().map(|&s|(s,Request {sample:Some((cfg(),seed))})).collect();
            let baseline = old(&rows);
            let actual = new(&rows);
            for (i,slot) in order.iter().enumerate(){
                let a=baseline[i].as_ref().unwrap().1;
                let b=actual[i].as_ref().unwrap().1;
                println!("SEED {seed} order {order:?} index {i} slot {slot} old {a} new {b}");
                assert_ne!(a,seed);
                assert_eq!(b,seed);
            }
        }
    }
    let greedy=[(0usize,Request{sample:None})];
    assert!(old(&greedy)[0].is_none() && new(&greedy)[0].is_none());
}
""")
PY
trap 'unlink "$prog"' EXIT
"$prog" --nocapture --test-threads=1
