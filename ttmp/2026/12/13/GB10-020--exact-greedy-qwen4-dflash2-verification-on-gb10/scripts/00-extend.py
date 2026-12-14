#!/usr/bin/env python3
"""Extend the existing native CLI parity test in a temporary build. Restore via 00-build.sh."""
from pathlib import Path
import sys

assert Path(".probe-root").is_file()
p=Path("crates/cli/src/bin/perf_qwen4_cuda.rs")
s=p.read_text()
probes=s[s.index('        let workloads = ['):].split('[',1)[1].split('];',1)[0]
for k in ("code","prose","struct"):
    probes=probes.replace('("'+k+'",','("long_'+k+'",')
assert probes.count("long_")==3 and s.count('        let mut spec_outputs')==1
point=s.index('            ];\n            let mut spec_outputs')
s=s[:point]+probes.rstrip()+'\n'+s[point:]
assert s.count('generate_stream(&ids, 64,')==2
s=s.replace('generate_stream(&ids, 64,','generate_stream(&ids, if name.starts_with("long_") { 128 } else { 64 },')
s=s.replace('        let t0 = std::time::Instant::now();','''        if has("--dense-bf16") {opts.fp8_dense_in=false;}
        if has("--unembed-bf16") {opts.fp8_unembed=false;}
        println!("OPTIONS {opts:?}");
        let t0 = std::time::Instant::now();''',1)
for mark,mode in [('                spec_outputs.push(out);','draft'),('                let matched =','plain')]:
    assert s.count(mark)==1
    s=s.replace(mark,'                println!("ROW '+mode+' {name} {} {} {} {} {} {:?} {:?}", st.prefill_secs,st.verify_secs,st.rounds,st.accepted,st.drafted,ids,out);\n'+mark)
p.write_text(s)
