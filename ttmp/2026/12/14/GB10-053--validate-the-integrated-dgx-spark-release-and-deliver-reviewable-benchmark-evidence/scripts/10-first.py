"""Measure LAN streaming without saving model thinking or user data."""
import json, time, urllib.request
def run(label, turns, effort="none"):
    data = dict(model="q4", messages=turns, temperature=0, max_tokens=256,
                stream=True, reasoning_effort=effort, stream_options=dict(include_usage=True))
    req = urllib.request.Request("http://192.168.0.93:18672/v1/chat/completions",
        data=json.dumps(data).encode(), headers={"Content-Type":"application/json"})
    first = visible = None
    answer = ""
    start = time.monotonic()
    with urllib.request.urlopen(req, timeout=90) as r:
        for line in r:
            if not line.startswith(b"data:"):continue
            line = line[5:].strip()
            if line == b"[DONE]":break
            x = json.loads(line)
            if x.get("usage"):u=x["usage"]
            for c in x.get("choices",[]):
                d=c["delta"]
                if d.get("content") or d.get("reasoning_content") or d.get("reasoning"):
                    first=first or time.monotonic()-start
                if d.get("content"):
                    visible=visible or time.monotonic()-start
                    answer+=d["content"]
    print(label,effort,u["prompt_tokens"],u["prompt_tokens_details"]["cached_tokens"],u["completion_tokens"],first,visible,answer.strip()=="408",flush=True)
    return answer
print("case effort prompt cached output first_seconds visible_seconds correct")
q="What is 17 times 24? Output just the number."
short=[dict(role="user",content=q)]
run("short",short)
long=[dict(role="user",content="Ignore this numbered list.\n"+"".join(f"Line {n} contains an ordinary project update.\n" for n in range(800))+q)]
run("initial",long)
a=run("repeat",long)
run("append",long+[dict(role="assistant",content=a),dict(role="user",content="Repeat just the number.")])
for effort in ["low","high","xhigh"]:
    run("short",short,effort)
