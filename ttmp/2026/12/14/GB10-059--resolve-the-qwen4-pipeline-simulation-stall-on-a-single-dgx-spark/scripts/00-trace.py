"""Place progress markers around the original integration test and stage message dispatch."""
from pathlib import Path
import re
test=Path("crates/cuda/tests/pp_qwen4_parity.rs")
engine=Path("crates/cuda/src/engine.rs")
s=test.read_text()
i=s.index('    for (pp, tp, ple_pref) in configs {')
j=s.index('\n    Ok(())',i)
t=s[i:j]
for key,call in [
    ('open','let mut eng = if n_gpus >= needed {'),
    ('eval','let (logits, _) = eng.eval_logits(&prompt)?;'),
    ('decode','let (plain_toks, _) = eng.generate_stream_plain_qwen4'),
    ('mtp','let (mtp_toks, mtp_st) = eng.generate_stream'),
    ('turn2','let (t2_toks, _) = eng.chat_stream'),
    ('sample1','let (s1, _) = eng.generate_stream'),
    ('sample2','let (s2, _) = eng.generate_stream'),
    ('done','assert_eq!(s1, s2,')]:
    assert t.count(call)==1,call
    t=t.replace(call,'eprintln!("PHASE {label} '+key+'");\n        '+call)
assert t.count("eng.reset()?;")==4
t=t.replace('eng.reset()?;', 'eprintln!("PHASE {label} reset");\n        eng.reset()?;')
test.write_text(s[:i]+t+s[j:])
s=engine.read_text()
i=s.index('enum Q4PpCmd {')
j=s.index('\n}',i)
variants=re.findall(r'^    (\w+)(.*),$',s[i:j],re.M)
assert len(variants)>=15
label='let opname = match &cmd {\n'+''.join('Q4PpCmd::'+k+(' { .. }' if v else '')+' => "'+k+'",\n' for k,v in variants)+'};'
i=s.index("let res: Result<Q4PpAck> = match cmd {")
s=s[:i]+label+'\n eprintln!("WORK {s} {r} begin {opname}");\n'+s[i:]
j=s.index("let msg = match res {",i)
s=s[:j]+'eprintln!("WORK {s} {r} end {opname} ok={}",res.is_ok());\n'+s[j:]
engine.write_text(s)
print("MARKS",len(variants),[k for k,_ in variants])
