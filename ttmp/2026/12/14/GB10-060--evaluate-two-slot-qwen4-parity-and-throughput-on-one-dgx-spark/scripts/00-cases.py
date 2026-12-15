#!/usr/bin/env python3
"""Generate the public transfer inputs at build time. Keep the GB10-031 worker methods unchanged."""
import hashlib,json,sys
from pathlib import Path
inp,probe,dest=map(Path,sys.argv[1:])
assert hashlib.sha256(inp.read_bytes()).hexdigest()=="394ae5f1a969e366246367178eaffa8dd6b5e6c82434c8e2ae51506beb522f51"
data=json.loads(inp.read_bytes())
cases={}
for i,key,seed in sorted(data["jobs"]):
    cases.setdefault(key,seed)
assert len(cases)==15 and data["warmup"] not in cases
src=probe.read_text()
assert src.count("Runner::Tp1")==1
start=src.index("            // Test the public")
end=src.index("            for (idx,row)",start)
decl=['            let prompts = [']
for key,seed in cases.items():
    rec=data["fixtures"][key]
    roles=[m["role"] for m in rec["messages"]]
    assert roles in (["user"],["system","user"])
    def literal(s):
        # Rust raw strings preserve mixed scripts, newlines, quotes and backslashes exactly.
        assert '"###' not in s and '\r' not in s
        return 'r###"'+s+'"###'
    messages=",".join("("+literal(m["role"])+","+literal(m["content"])+")" for m in rec["messages"])
    decl.append('                ("'+key+'", &['+messages+'] as &[(&str,&str)], '+str(rec["thinking"]).lower()+', '+str(seed)+'u64),')
    print("CASE",key,rec["category"],roles,seed)
decl.append('''            ];
            let ids:Vec<Vec<u32>>=prompts.iter().map(|(_,parts,think,_)| {
                let msgs=parts.iter().map(|&(role,body)|serve::qwen4_chat::Qwen4Message {
                    role:role.into(),
                    content:vec![serve::qwen4_chat::Qwen4ContentPart::Text(body.into())],
                    ..Default::default()
                }).collect::<Vec<_>>();
                let effort=if *think {"high"}else{"none"};
                Ok(serve::qwen4_chat::render_qwen4_tokens(&tok,&msgs,None,Some(*think),Some(effort))?.0)
            }).collect::<Result<_>>()?;
''')
src=src[:start]+"\n".join(decl)+src[end:]
seed="let start: u64 = [37,7632647173703958409,u64::MAX][k];"
assert src.count(seed)==1
src=src.replace(seed,"let start: u64 = prompts[k].3;")
src=src[:src.index("            let n=runner.n_slots;")]+'''            if runner.n_slots == 1 {
                for k in 0..prompts.len(){ordinary(&mut runner,k)?;}
            } else {
                assert_eq!(runner.n_slots,2);
                let a=usize::from(has("--invert"));
                let spec=runner.has_draft();
                for i in (0..prompts.len()).step_by(2){
                    let j=(i+1)%prompts.len();
                    batch(&mut runner,&format!("pair{}",i/2),&[(a,i),(1-a,j)],spec)?;
                }
            }
            return Ok(());
        }
'''
dest.write_text(src)
print("GENERATED",hashlib.sha256(dest.read_bytes()).hexdigest(),len(src.encode()))
