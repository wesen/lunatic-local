#!/usr/bin/env python3
"""Only in the isolated diagnostic tree. Match the checkpoint chat template and output boundary.
Supported here: the pinned single-user text prompts, no history, system prompt, tools or stop strings.
"""
from pathlib import Path

assert Path(".probe-root").exists()
lib=Path("crates/serve/src/lib.rs")
s=lib.read_text()
i=s.index('        if effort_str == "0" {',s.index("pub fn render_chat_inkling_effort"))
j=s.index('\n        s\n',i)
s=s[:i]+s[j:]
# End of the thinking message precedes the answer. Retain the model's end-of-sampling token.
i=s.index('                let mut extra_stops = Vec::new();',s.index('let runner = cuda::CudaEngine::open_auto('))
j=s.index('                let model_name = model',i)
assert 'tok.encode("<|end_message|>")' in s[i:j] and j-i<500
s=s[:i]+"                let extra_stops = Vec::new();\n"+s[j:]
lib.write_text(s)

http=Path("crates/serve/src/http.rs")
s=http.read_text()
i=s.index('    while let Some(t) = rx.recv().await {',s.index("pub async fn drive_openai_chat_stream"))
j=s.index('        if let Some(p) = phase.as_mut()',i)
assert 'count += 1' in s[i:j]
s=s[:i]+'    let mut in_thought = false;\n'+s[i:j]+'''        match t {
            200001 | 200010 => continue, // message opener or end marker
            200008 => { in_thought = true; continue; }
            200004 => { in_thought = false; continue; }
            _ => (),
        }
        if in_thought {
            if let Some(d) = r_dec.push_token(tok, t) {
                if !emit(OpenAiDelta::Reasoning(d)) {
                    closed = true;
                    break;
                }
            }
            continue;
        }
'''+s[j:]
http.write_text(s)
