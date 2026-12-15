"""Run from the SSH client machine with the local forward open."""
import json
from urllib.request import Request, urlopen

base = "http://127.0.0.1:18672/v1"
with urlopen(base + "/models", timeout=10) as response:
    models = json.load(response)
    print("MODELS", models)
model = models["data"][0]["id"]
body = dict(model=model, stream=True, temperature=0, max_tokens=64,
            messages=[dict(role="user", content="What is 17 times 24? Reply only with the number.")])
req = Request(base + "/chat/completions", data=json.dumps(body).encode(),
              headers={"Content-Type": "application/json", "Authorization": "Bearer local"})
answer = []
done = False
with urlopen(req, timeout=60) as response:
    print(response.status, response.headers.get_content_type())
    for line in response:
        if not line.startswith(b"data:"):
            continue
        payload = line[5:].strip()
        if payload == b"[DONE]":
            done = True
            break
        for choice in json.loads(payload)["choices"]:
            answer.append(choice["delta"].get("content") or "")
text = "".join(answer).strip()
print("ANSWER", repr(text), "DONE", done)
assert done and "408" in text
