#!/usr/bin/env python3
"""Derive independent candidates in an isolated source tree."""
import sys
from hashlib import sha256
from pathlib import Path

here = Path(__file__).resolve().parent
src = Path(sys.argv[1])/"crates/cuda/src"
arm = sys.argv[2]
draft, runner = src/"qwen4_dflash2.rs", src/"qwen4_runner.rs"
assert arm in {"base","fill","large","feedback","combined"}
if arm=="base":
    base = draft.with_suffix(".rs.33base").read_bytes()
    assert sha256(base).hexdigest()=="fa2fe23d83d60d8a4df82917edb8c7c60e09fe1b13927c9049ac59c73ef9bedf"
    d = base.decode()
else:
    d = draft.read_text()
    assert "fn finish_qwen_prior(" in d

def once(s, old, new):
    assert s.count(old)==1, old
    return s.replace(old,new)

if arm in ("large","combined"):
    # Match the measured 61,440-row total Inkling budget. Retain the 4,096-row ring.
    d = once(d, "SL_STATIC: usize = 36_864;", "SL_STATIC: usize = 57_344;")
inspection = (here/"01-inspect.rs").read_text().replace("CHECK_ROWS","static_len" if arm=="base" else "total_len")
insert = "                Some(Df2Shortlist {"
draft.write_text(once(d, insert, inspection+insert))
if arm in ("feedback","combined"):
    r = runner.read_text()
    # Initial anchor and only accepted/corrected IDs that were actually emitted.
    # The next proposal is recorded inside the graph. Added IDs affect the following one.
    for key,args in (("            self.suffix.push_tokens(&[tok0]);", "&[tok0]"),
                     ("                self.suffix.push_tokens(&out_toks[..produced]);", "&out_toks[..produced]")):
        indent = key[:len(key)-len(key.lstrip())]
        if "produced" in args:
            key = """                    cur_tok = t;
                }
            }
"""
            extra="""                if let Some(df2) = &mut self.dflash2 {
                    df2.note_tokens_async(&self.stream, &self.kernels, &self.weights.lm_head, &out_toks[..produced])?;
                }
"""
            r=once(r,key,key[:-len("            }\n")]+extra+"            }\n")
        else:
            extra = "\n".join(indent+line for line in (
                "if let Some(df2) = &mut self.dflash2 {",
                "    df2.note_tokens_async(&self.stream, &self.kernels, &self.weights.lm_head, "+args+")?;",
                "}"))
            r=once(r,key,key+"\n"+extra)
    runner.write_text(r)
