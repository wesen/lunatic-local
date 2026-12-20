"""Isolated test policy. Grant two distinct fixture clients the Audit mode only."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from hashlib import sha256
import json
import sys

from infer import Client


def rejected(call):
    try:
        call()
    except RuntimeError:
        return
    raise AssertionError("operation should have failed")


def run(client, **selection):
    events = list(client.infer(input="Show a Rust loop printing π and write a unit test.",
                               parameters={"max_tokens": 32, "temperature": 0}, **selection))
    first, last = events[0], events[-1]
    assert first["type"] == "inference.start" and last["type"] == "inference.complete"
    text = "".join(e["text"] for e in events if e["type"] == "text.delta")
    assert text
    tokens = [e["value"] for e in events if e["type"] == "program.event"]
    if tokens:
        assert [e["n"] for e in tokens] == list(range(last["usage"]["completion_tokens"]))
        result, = [e for e in events if e["type"] == "program.result"]
        assert result["value"] == {"sent": len(tokens)} and result["lost"] == result["dropped"] == 0
    saved = client.invocation(first["id"])
    assert saved["complete"]["usage"] == last["usage"]
    print(json.dumps(dict(id=first["id"], mode=first["mode"], events=len(tokens),
                          usage=last["usage"], digest=sha256(text.encode()).hexdigest())))
    return text, tokens, first, last


def main(url, operator, client, reader):
    op, c, other = [Client(url, token) for token in (operator, client, reader)]
    artifact = {"version": 2, "handlers": [
        {"version": 1, "hook": "delivery_id", "code": [
            {"line": 1, "op": {"field": [0, "index"]}}, {"line": 1, "op": {"emit": [0]}}]},
        {"version": 1, "hook": "request_end", "code": [
            {"line": 1, "op": {"field": [0, "sent"]}}, {"line": 1, "op": {"const": [1, 0]}},
            {"line": 1, "op": {"add": ["sent", 1, 0]}}]}]}
    definition = dict(name="Observe", artifact=artifact, results=["sent"], result_types={"sent": "counter"},
                      events={"delivery_id": {"channel": "delivered", "fields": ["n"]}})
    baseline = run(op, programs=[])
    ref = op.register(definition)["ref"]
    a = op.publish("Audit", [ref])["ref"]
    b = op.publish("Audit", [])["ref"]
    assert {m["ref"] for m in c.modes()} == {a, b}
    assert any(p["ref"] == ref for p in op.programs())
    rejected(Client(url, "not-authorized").modes)
    rejected(lambda: c.register(definition))
    rejected(lambda: list(c.infer(programs=[definition], input="x")))
    rejected(lambda: list(c.warmup(mode=a, input="x")))
    rejected(lambda: list(c.infer(mode="Other", input="x")))
    rejected(lambda: op.unload("programs", ref))
    rejected(lambda: op.register(dict(definition, events={"delivery_id": {"channel":"x","fields":[]}})))
    inline = run(op, programs=[definition])
    assert inline[1] and baseline[0] == inline[0]
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = [pool.submit(run, c, mode=a), pool.submit(run, other, mode="Audit")]
        old, new = (task.result() for task in tasks)
    assert old[0] == new[0] == baseline[0] and old[1] == inline[1] and not new[1]
    assert old[2]["mode"]["ref"] == a and new[2]["mode"]["ref"] == b
    assert "execution" not in old[3] and "execution" in baseline[3]
    rejected(lambda: other.invocation(old[2]["id"]))
    with closing(c.infer(mode=a, input="Write a long Python tutorial.", max_tokens=512)) as stream:
        assert next(stream)["type"] == "inference.start"
        assert next(stream)["type"] in ("text.delta","program.event")
    again = run(c, mode=a)
    assert again[1] == old[1]
    for pin in (a,b):
        op.unload("modes",pin)
    op.unload("programs",ref)
    print("PASS authorization, inline, pin, concurrency, cancellation recovery and retirement")


if __name__ == "__main__":
    main(*sys.argv[1:])
