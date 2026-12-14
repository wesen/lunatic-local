#!/usr/bin/env python3
"""Emit exact answer and follow-up IDs after the measured sections of the built-in retrieval case."""
from pathlib import Path

assert Path(".probe-root").is_file()
p=Path("crates/cli/src/bin/perf_inkling.rs")
s=p.read_text()
for key,statement in [
    ('        let ans_txt = tok.decode(&ans_ids)?;', '        println!("ANSWER pos={} ids={ans_ids:?}", runner.pos());'),
    ('            let mut m1_tok = *ds_out.last().unwrap_or(&371);','            println!("FOLLOW pos={} ids={ds_out:?}",runner.pos());'),
]:
    assert s.count(key)==1
    s=s.replace(key,statement+'\n'+key)
p.write_text(s)
