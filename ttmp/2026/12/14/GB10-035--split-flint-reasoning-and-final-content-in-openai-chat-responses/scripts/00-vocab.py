#!/usr/bin/env python3
"""Read only the GGUF vocabulary and control-token metadata on the Spark, using its existing llama.cpp checkout."""
import hashlib
from pathlib import Path
import subprocess
import sys

src, model = map(Path,sys.argv[1:])
sys.path.insert(0,str(src/"gguf-py"))
from gguf import GGUFReader

print("SOURCE",subprocess.check_output(["git","-C",str(src),"rev-parse","HEAD"],text=True).strip())
r = GGUFReader(model)
def raw(f,i=0):
    return f.parts[f.data[i]].tobytes()
for name in ("general.architecture","tokenizer.ggml.pre"):
    print(name,raw(r.get_field(name)).decode())
t = r.get_field("tokenizer.ggml.tokens")
types = r.get_field("tokenizer.ggml.token_type")
print("TOKENS",len(t.data))
ids = {raw(t,i):i for i in range(len(t.data))}
for name in (b"<think>",b"</think>",b"<|user|>",b"<|assistant|>",b"<tool_call>",b"</tool_call>"):
    i = ids.get(name)
    ty = int(types.parts[types.data[i]][0]) if i is not None and types else None
    print("TOKEN",name.decode(),i,ty)
key = r.get_field("tokenizer.chat_template")
if key:
    template = raw(key)
    print("TEMPLATE",hashlib.sha256(template).hexdigest(),len(template))
    for line in template.decode().splitlines():
        if "think" in line: print("THINK",line.strip())
