"""Use a disposable, isolated test server. No filesystem operations."""
import json
import sys
from infer import Client

client = Client(sys.argv[1], sys.argv[2])
tools = [{"type":"function","function":{"name":"read_file","description":"Read project text.",
          "parameters":{"type":"object","properties":{"path":{"type":"string"}},"required":["path"]}}}]
history = [{"role":"system","content":"You are a coding agent in a real project. Use the provided tools to investigate the code. Always call read_file before discussing a file. Never ask the user to paste code."},
           {"role":"user","content":"Use read_file on sum.py, then tell me what the bug is."}]
for step in range(2):
    rows = list(client.infer(programs=[], messages=history, tools=tools, max_tokens=160, temperature=0))
    complete = rows[-1]
    text = "".join(e["text"] for e in rows if e["type"] == "text.delta")
    calls = [e for e in rows if e["type"] == "tool.call"]
    print(json.dumps([complete["id"], complete["finish_reason"], text, calls, complete["usage"]]))
    if step == 0:
        call, = calls
        assert call["name"] == "read_file" and call["arguments"] == {"path":"sum.py"}
        history += [{"role":"assistant","content":text,"tool_calls":[{"type":"function","id":call["call_id"],
                     "function":{"name":call["name"],"arguments":json.dumps(call["arguments"])}}]},
                    {"role":"tool","tool_call_id":call["call_id"],"content":"def sum(a,b): return a-b"}]
    else:
        assert text and not calls
