#!/usr/bin/env python3
"""Use a long exact comparison to exercise suffix matches, recording the widths actually used."""
import json
import sys
from pathlib import Path
d = json.loads(Path(sys.argv[1]).read_text())
f = d["fixtures"][d["saturation"]]
assert len(f["messages"]) == 1 and not f["thinking"]
p = Path("crates/cli/src/bin/perf_qwen4_cuda.rs")
s = p.read_text()
a = s.index('            let prompts = [')
b = s.index('            let mut spec_outputs',a)
s = s[:a] + '            let prompts = [("jsonl", ' + json.dumps(f["messages"][0]["content"]) + ', "off")];\n' + s[b:]
assert s.count('generate_stream(&ids, 64,')==2
s = s.replace('generate_stream(&ids, 64,', 'generate_stream(&ids, iters,')
for mark,mode in [('                spec_outputs.push(out);','draft'),('                let matched =','plain')]:
    assert s.count(mark)==1
    s=s.replace(mark,'                println!("ROW '+mode+' {name} {} {} {} {} {} {:?} {:?}", st.prefill_secs,st.verify_secs,st.rounds,st.accepted,st.drafted,ids,out);\n'+mark)
p.write_text(s)
r = Path("crates/cuda/src/qwen4_runner.rs")
q = r.read_text()
for needle, repl in [
    ('let mut ema_acc = 3.5f32;', 'let mut widths = [0usize;5]; let mut ema_acc = 3.5f32;'),
    ('self.ensure_graph_df2_round(w_idx, short_ctx)?;', 'widths[w_idx]+=1; self.ensure_graph_df2_round(w_idx, short_ctx)?;'),
    ('stats.verify_secs = t_dec.elapsed().as_secs_f64();\n            return Ok(stats);',
     'stats.verify_secs = t_dec.elapsed().as_secs_f64();\n            println!("WIDTHS {widths:?}"); return Ok(stats);')]:
    assert q.count(needle)==1,needle
    q=q.replace(needle,repl)
needle = 'if let Some(g) = g_opt {\n                    g.launch(&self.stream)?;\n                }\n                self.stream.synchronize()?;'
if needle in q:
    # Observe a skipped round before trying to consume its unwritten host buffer.
    assert q.count(needle)==1
    q=q.replace(needle, needle.replace('}\n                self.stream','} else { anyhow::bail!("PROBE: no verify graph or eager work submitted"); }\n                self.stream'))
r.write_text(q)
