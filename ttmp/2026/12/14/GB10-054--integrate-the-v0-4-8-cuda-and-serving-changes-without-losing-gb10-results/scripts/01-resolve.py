#!/usr/bin/env python3
"""Reproduce the v0.4.8 conflict resolution from the diff3 checkout of the two saved heads."""
import re,textwrap,hashlib
from pathlib import Path
conflict=re.compile(r"^<<<<<<< HEAD\n(.*?)^\|{7} 2f366c8\n(.*?)^=======\n(.*?)^>>>>>>> origin/main\n",re.M|re.S)
def replace(s,a,b,n=1):
    assert s.count(a)==n,(a,s.count(a))
    return s.replace(a,b)
def resolve(name,handlers,after=lambda s:s):
    p=Path("crates")/name
    original=p.read_text()
    matches=list(conflict.finditer(original))
    assert len(matches)==len(handlers) and original.count("<<<<<<< HEAD")==len(handlers)
    i=iter(handlers)
    s=conflict.sub(lambda m:next(i)(m[1],m[3]),original)
    result=after(s)
    assert "<<<<<<<" not in result
    p.write_text(result)
    print(p,len(matches),hashlib.sha256(result.encode()).hexdigest())

resolve("cli/src/lib.rs",[lambda a,b:b[:b.index("  --draft")]+a[a.index("  --draft"):]])
resolve("cuda/src/engine.rs",[lambda a,b:a.splitlines(True)[0]+b.splitlines(True)[1]])
resolve("serve/tests/pure.rs",[lambda a,b:a+b])

guard="        let mut guard = CancelOnDrop::new(job.cancel.clone());\n"
def chat(a,b):
    return guard+replace(a,"        let mut msg =", "        guard.disarm();\n        let mut msg =")
def finish(s):
    # Keep the new upstream thinking controls for both ChatML paths.
    start=s.index("    if is_qwen4 && images.is_empty() {")
    end=s.index("        let rich = ",start)
    branch,controls=s[start:end].split("\n",1)
    s=s[:start]+textwrap.indent(textwrap.dedent(controls),"    ")+branch+"\n"+s[end:]
    # Anthropic uses an architecture test for tool calls. OpenAI uses
    # a broader test for the shared Qwen/Flint text and reasoning stream.
    s=replace(s,"    model: String,\n    split_reasoning:", "    model: String,\n    is_qwen4: bool,\n    split_reasoning:")
    s=replace(s,"        split_reasoning: matches!", "        is_qwen4: ctx.is_qwen4,\n        split_reasoning: matches!")
    s=replace(s,"    let is_qwen4 = ctx.is_qwen4;\n","",2)
    s=replace(s,"        stamp_output_ids(&mut output);", "        guard.disarm();\n        stamp_output_ids(&mut output);")
    s=replace(s,"        tok,\n        is_qwen4,\n        qwen4_thinking_open,", "        tok,\n        split_reasoning,\n        qwen4_thinking_open,")
    s=replace(s,"    is_qwen4: bool,\n    qwen4_thinking_open: bool,", "    split_reasoning: bool,\n    qwen4_thinking_open: bool,")
    return s.replace("Qwen4Phase::","ChatPhase::").replace("Qwen4Action::","ChatAction::")

resolve("serve/src/http.rs",[
    lambda a,b:b,lambda a,b:b,lambda a,b:b,chat,
    lambda a,b:guard+replace(a,"if is_qwen4 {","if job.is_qwen4 {"),
],finish)
