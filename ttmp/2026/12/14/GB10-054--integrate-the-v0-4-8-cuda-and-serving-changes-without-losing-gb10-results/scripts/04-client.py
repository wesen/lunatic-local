"""Exercise the existing two clients and the changed Qwen4 Messages and cancellation paths."""
from hashlib import sha256
from time import monotonic_ns
import http.client, json, runpy, sys

port, family = sys.argv[1:]
common = runpy.run_path("repo/ttmp/2026/12/14/GB10-051--separate-qwen3-reasoning-from-visible-answers-on-the-spark-http-server/scripts/02-http.py")
if not family.startswith("q4-"):
    sys.exit(0)

def post(path, obj):
    c = http.client.HTTPConnection("127.0.0.1", int(port), timeout=120)
    body = json.dumps(obj, separators=(",", ":")).encode()
    c.request("POST", "/v1/" + path, body, {"Content-Type": "application/json"})
    r = c.getresponse()
    assert r.status == 200, (r.status, r.read())
    return c, r, sha256(body).hexdigest()

def messages(thinking, stream):
    obj = dict(model=common["model"], max_tokens=64, temperature=0, stream=stream,
               messages=[dict(role="user", content="What is 17 times 24? Give the number and nothing else.")],
               thinking=thinking)
    c, r, digest = post("messages", obj)
    if stream:
        events = [json.loads(line[5:]) for line in r if line.startswith(b"data:")]
        assert events[0]["type"] == "message_start" and events[-1]["type"] == "message_stop"
        usage = events[0]["message"]["usage"].copy()
        blocks, opened = [], set()
        for e in events:
            tag = e["type"]
            if tag == "content_block_start":
                assert len(blocks) == e["index"]
                blocks.append(e["content_block"].copy())
                opened.add(e["index"])
            if tag == "content_block_delta":
                assert e["index"] in opened
                block = blocks[e["index"]]
                k = block["type"]
                assert e["delta"]["type"] == k + "_delta"
                block[k] += e["delta"][k]
            if tag == "content_block_stop":
                opened.remove(e["index"])
            if tag == "message_delta":
                stop = e["delta"]["stop_reason"]
                usage.update(e["usage"])
        assert not opened
    else:
        obj = json.loads(r.read())
        usage, blocks, stop = obj["usage"], obj["content"], obj["stop_reason"]
    c.close()
    text = [(block["type"], block[block["type"]]) for block in blocks]
    print("MESSAGE", json.dumps(dict(family=family, stream=stream, request_sha256=digest, usage=usage,
        status=stop, text=text, thinking=thinking), separators=(",", ":")))

for think in [dict(type="disabled"), dict(type="enabled", budget_tokens=1024)]:
    for stream in [False, True]:
        messages(think, stream)

# Same disconnect and follow-up limits as issue27_qwen4_anthropic_thinking_stray_close_and_sse_disconnect.
def chat(text, limit, stream):
    return post("chat/completions", dict(model=common["model"], max_completion_tokens=limit, temperature=0,
                reasoning_effort="none", messages=[dict(role="user",content=text)], stream=stream))
prompt = "List the integers from one to one thousand, separated by a comma and a space."
c, r, first = chat(prompt, 450, True)
chunks = []
for line in r:
    if line.startswith(b"data:"):
        chunks.append(line.decode().strip())
        if len(chunks) == 3:
            break
assert len(chunks) == 3 and "[DONE]" not in chunks[-1]
r.close()
c.close()
start = monotonic_ns()
c, r, second = chat("after disconnect", 3, False)
reply = json.loads(r.read())
elapsed = (monotonic_ns()-start)/1e6
c.close()
print("FOLLOW", json.dumps(dict(first=first, second=second, chunks=chunks, prompt=prompt, elapsed_ms=elapsed,
    usage=reply["usage"], choices=reply["choices"]), separators=(",", ":")))
