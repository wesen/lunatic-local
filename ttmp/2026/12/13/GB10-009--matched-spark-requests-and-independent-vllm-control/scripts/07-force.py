#!/usr/bin/env python3
"""Use actual target states and proposal code on two known token histories.
Run on a disposable source tree via 07-force.sh. This cannot measure live throughput.
"""
import json, runpy, sys
from pathlib import Path
here=Path(__file__).resolve().parent
base=here/"../../GB10-007--cost-and-acceptance-of-gb10-verification-widths/scripts"
assert Path(".probe-root").exists()
vllm={line.split()[1]:json.loads(line.split(" ",2)[2]) for line in (here/"03-ids.txt").read_text().splitlines() if line.startswith("IDS ")}
assert len(vllm)==3
sys.argv=[str(base/"03-trace.py"),"true"]
runpy.run_path(sys.argv[0], run_name="__main__")
r=Path("crates/cuda/src/runner.rs")
s=r.read_text()
def change(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
change("label:&str, ids:&[u32], n:usize","label:&str, ids:&[u32], n:usize, other:&[u32]")
change("let mut truth=vec![token];",'''let mut predictions=vec![token];
        if !other.is_empty() { assert_eq!(n,other.len()); assert_eq!(other[0],token); }
        let mut truth=vec![token];''')
change("token=self.step_m1_taps(token)?;",'''let y=self.step_m1_taps(token)?;
            predictions.push(y);
            token=if other.is_empty(){y}else{other[j+1]};''')
i=s.index('        self.reset()?;',s.index('println!("TRUTH {label}'))
j=s.index('        Ok(truth)',i)
r.write_text(s[:i]+'''        println!("PREDICTIONS {label} {predictions:?}");
        if other.is_empty() {
            self.reset()?;
            let (check,stats)=self.generate_stream(ids,n,None,&mut |_|true)?;
            assert_eq!(truth,check);
            println!("CHECK {label} {} {} {} {:.6}",stats.rounds,stats.drafted,stats.accepted,stats.verify_secs);
        }
'''+s[j:])
p=Path("crates/cli/src/bin/perf_inkling.rs")
s=p.read_text()
i=s.index('        for (name,prompt,effort,n) in [')
j=s.index('        return Ok(());',i)
k=[]
for name,d in vllm.items():
    assert len(d["generated"])==160
    for arm,forced in (("local",[]),("forced",d["generated"])):
        k.append(f'''        {{
            let out=r.trace_gb7("{name}-{arm}",&{d["prompt"]},160,&{forced})?;
            println!("DECODED {name}-{arm} {{:?}}",tok.decode(&out)?);
        }}
''')
p.write_text(s[:i]+''.join(k)+s[j:])
