"""Run the compiled code.inference document with observer and width selection."""
import json
from hashlib import sha256
import sys
from pathlib import Path
from infer import Client

url, token, path = sys.argv[1:]
client = Client(url, token)
document = json.loads(Path(path).read_text())
document["modes"].append(dict(name="Unobserved",programs=["AdaptiveSpeculation","CodeSampler"]))
pins = client.install(document)
pin = pins["FastCode"]
for prompt in ["Write a Rust parser with tests.", "Name two large prime numbers."]:
    stream = list(client.infer(model="qwen4", mode=pin, input=prompt, max_tokens=64,
                              temperature=0.6, seed=17))
    summary = client.invocation(stream[0]["id"])
    usage = stream[-1]["usage"]
    assert summary["complete"]["usage"] == usage
    results = {r["program"]:r for r in summary["results"]}
    result = results["AcceptanceMetrics"]
    assert result["lost"] == result["dropped"] == 0
    metrics = result["value"]
    bins = metrics["latency_by_width"]
    assert metrics["evaluated"] == sum(int(width)*sum(values.values()) for width, values in bins.items())
    assert metrics["evaluated"] >= metrics["accepted"] >= 0
    rejects = [e["value"] for e in stream if e["type"] == "program.event" and e["channel"] == "rejection"]
    assert all(set(e)=={"position","width","elapsed"} for e in rejects)
    assert usage["completion_tokens"] > 0 and any(e["type"]=="text.delta" for e in stream)
    control = list(client.infer(model="qwen4", mode=pins["Unobserved"], input=prompt,
                                max_tokens=64, temperature=0.6, seed=17))
    def fingerprint(events):
        text = "".join(e["text"] for e in events if e["type"]=="text.delta")
        return sha256(text.encode()).hexdigest()
    assert not any(e.get("program") == "AcceptanceMetrics" for e in control)
    print(json.dumps(dict(id=stream[0]["id"],mode=pin,usage=usage,metrics=metrics,rejections=rejects,
                          digest=fingerprint(stream),control_digest=fingerprint(control),
                          control_usage=control[-1]["usage"])))
    assert fingerprint(stream)==fingerprint(control)
