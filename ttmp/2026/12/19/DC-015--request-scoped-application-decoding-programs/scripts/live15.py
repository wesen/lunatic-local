"""Synthetic DC-015 Spark experiment. See prepare/run in the ticket diary."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import urllib.error
import urllib.request

BASE = "http://127.0.0.1:18764/v1/chat/completions"
CATALOG = Path("private/profiles.json")
SOCKET = "private/operator15.sock"
# Public fixture credential for an isolated loopback test server only.
TOKEN = "dc15-local-fixture"
TOOLS = [{"type": "function", "function": {
    "name": "lookup",
    "parameters": {"type": "object", "required": ["urgent"],
                   "properties": {"urgent": {"type": "boolean"}}}}}]
OPTIONS = ['{"ok":true}', '{"ok":false}']


def prepare():
    sampler = json.loads(Path("dc-square.json").read_text())
    profiles = {
        "json": {"outputs": OPTIONS},
        "sampled": {"outputs": OPTIONS, "sampler": sampler},
        "text": {"outputs": ["café — 東京"]},
        "one": {"outputs": ["A"]},
        "tool": {"tools": TOOLS, "calls": [{"name": "lookup", "arguments": {"urgent": True}}]},
        "cancel": {"outputs": ["A number is 42. " * 48]},
    }
    # The compiler charges the bytes of every substring and matching edges.
    # A sum over all substrings is an upper bound even for an unbounded BPE length.
    lengths = [len(word.encode()) for spec in profiles.values() for word in spec.get("outputs", [])]
    lengths.append(len("\n<function=lookup>\n<parameter=urgent>\ntrue\n</parameter>\n</function>\n"))
    work = sum(n*(n+1)*(n+2)//6 + n*(n+1)//2 for n in lengths)
    policy = {"model": "q4", "max_work": work, "max_pinned_profiles": 2*len(profiles),
              "access": {hashlib.sha256(TOKEN.encode()).hexdigest(): list(profiles)},
              "profiles": profiles}
    CATALOG.parent.mkdir(exist_ok=True, mode=0o700)
    CATALOG.write_text(json.dumps(policy))
    print("prepared", CATALOG, "work budget", work)


def ctl(*args):
    return json.loads(subprocess.check_output(["./lunatic-local", "programs", "--socket", SOCKET, *args]))


def request(name, token=TOKEN, **params):
    payload = dict(model="q4", messages=[dict(role="user", content="Report whether the check passed.")],
                   reasoning_effort="none", temperature=0, seed=42, max_tokens=128)
    if name is not None:
        payload["decoding_profile"] = name
    if name == "tool":
        payload["tools"] = TOOLS
    payload.update(params)
    headers = {"Content-Type": "application/json", "User-Agent": TOKEN}
    if token:
        headers["Authorization"] = "Bearer " + token
    return urllib.request.urlopen(urllib.request.Request(
        BASE, json.dumps(payload).encode(), headers), timeout=120)


def rejected(name, **params):
    try:
        with request(name, **params):
            raise AssertionError("unexpected admission")
    except urllib.error.HTTPError as e:
        assert 400 <= e.code < 500, (e.code, e.read())
        print("rejected", name, e.code, e.read().decode())


def check(name, stream):
    with request(name, stream=stream, max_tokens=1 if name == "one" else 128) as response:
        revision = int(response.headers["x-decoding-profile-revision"])
        if stream:
            parts = []
            for line in response:
                if line.startswith(b"data: [DONE]"):
                    break
                if line.startswith(b"data: "):
                    parts.append(json.loads(line[6:])["choices"][0])
            else:
                raise AssertionError("incomplete SSE stream")
            finish = parts[-1]["finish_reason"]
            content = "".join(p["delta"].get("content", "") for p in parts)
            tools = [t for p in parts for t in p["delta"].get("tool_calls", [])]
        else:
            choice = json.load(response)["choices"][0]
            finish = choice["finish_reason"]
            content = choice["message"]["content"]
            tools = choice["message"].get("tool_calls", [])
    if name == "tool":
        assert finish == "tool_calls" and len(tools) == 1, (finish,tools)
        tool = tools[0]["function"]
        assert tool["name"] == "lookup" and json.loads(tool["arguments"]) == {"urgent": True}
    else:
        allowed = {"one": ["A"], "text": ["café — 東京"]}.get(name, OPTIONS)
        assert finish == "stop" and content in allowed and not tools, (finish, content, tools)
    return revision, finish, content


def measured(name, mode, stream):
    ctl("attach", "trace", "dc-probe15.json")
    try:
        revision, finish, content = check(name, stream)
        events = []
        while True:
            page = ctl("drain", "trace")
            assert not page["lost"], page
            if not page["events"]:
                break
            events.extend(page["events"])
        delivered = [e["values"] for e in events if e["hook"] == "delivery_id"]
        rounds = [e["values"] for e in events if e["hook"] == "round_end"]
        assert delivered and [i for i, _ in delivered] == list(range(len(delivered)))
        assert events[-1]["hook"] == "request_end" and events[-1]["values"] == [len(delivered), 1]
        ids = [int(token) for _, token in delivered]
        assert mode != "ordinary" or not rounds
        if name == "tool" and mode == "speculative":
            assert rounds, "no speculative verification"
        print(name, mode, "stream", stream, "revision", revision, finish, repr(content),
              "ids", ids, "rounds", len(rounds), "graphs", sum(r[-1] for r in rounds),
              "undelivered", sum(r[3]-r[4] for r in rounds))
        return ids
    finally:
        ctl("detach", "trace")


def run():
    assert not ctl("list"), "use a dedicated test server"
    rejected("json", token=None)
    rejected("json", token="other")
    rejected("unknown")
    rejected("tool", tools=[])
    rejected("tool", max_tokens=1)
    rejected("json", stop=["}"])
    rejected("json", reasoning_effort="high")
    ctl("attach", "global", "dc-square.json")
    try:
        rejected("json")
    finally:
        ctl("detach", "global")
    for name in ("json", "text", "sampled", "one", "tool"):
        ctl("attach", "ordinary", "dc-plain.json")
        try:
            ordinary = measured(name, "ordinary", False)
        finally:
            ctl("detach", "ordinary")
        speculative = measured(name, "speculative", True)
        assert ordinary == speculative, (name,ordinary,speculative)
    ctl("attach", "trace", "dc-probe15.json")
    try:
        with request("cancel", stream=True, max_tokens=1024) as response:
            for line in response:
                if b'"content"' in line:
                    break
            else:
                raise AssertionError("no partial stream")
        # The next single-slot request is a barrier for the prior worker.
        check("tool", False)
        outcomes = []
        while True:
            page = ctl("drain", "trace")
            assert not page["lost"]
            if not page["events"]:
                break
            outcomes.extend(e["values"] for e in page["events"] if e["hook"] == "request_end")
        partial, complete = outcomes
        assert partial[0] > 0 and partial[1] == 2 and complete[1] == 1, outcomes
        print("disconnect and subsequent tool completion", outcomes)
    finally:
        ctl("detach", "trace")
    check("json", True)
    with request(None, max_tokens=1) as response:
        assert "x-decoding-profile-revision" not in response.headers
        assert json.load(response)["usage"]["completion_tokens"] == 1
    print("PASS")


if __name__ == "__main__":
    if len(sys.argv) == 3:
        SOCKET = sys.argv[2]
    {"prepare": prepare, "run": run}[sys.argv[1]]()
