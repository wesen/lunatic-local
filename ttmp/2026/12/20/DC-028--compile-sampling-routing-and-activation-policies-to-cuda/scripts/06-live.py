"""Isolated single-slot policy qualification. Run from the Spark checkout root."""

import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep
import urllib.request

sys.path.insert(0, "tools/decoding-compiler")
from infer import Client, TransportError

HERE = Path(__file__).parent
BASE = "http://127.0.0.1:18828"
DOC = json.loads((HERE / "05-panel.json").read_text())
PROGRAMS = {p["name"]: p for p in DOC["programs"]}
PROMPT = "Write a Python function for a stable priority queue and provide tests."
WORDS = ['{"ok":true}', '{"ok":false}']


def emit(**fields):
    print(json.dumps(fields, separators=(",", ":")), flush=True)


def check(c, token):
    composition = sys.argv[2:] == ["--composition"]
    doc = (
        DOC
        if composition
        else {
            "programs": [p for p in DOC["programs"] if p["name"] != "CheckRows"],
            "modes": [m for m in DOC["modes"] if "CheckRows" not in m["programs"]],
        }
    )
    pins = c.install(doc)

    def begin(name, limit=64, temp=0, prompt=PROMPT):
        return c.infer(
            mode=pins[name], input=prompt, max_tokens=limit, temperature=temp, seed=42
        )

    def consume(label, events):
        ids, rounds = [], []
        counts = None
        start = perf_counter_ns()
        first = next(events)
        for e in events:
            if e["type"] == "program.event":
                v = e["value"]
                if e["channel"] == "token":
                    assert v["i"] == len(ids)
                    ids.append(int(v["id"]))
                else:
                    rounds.append(
                        [
                            int(v[k])
                            for k in ("position", "width", "matched", "callbacks")
                        ]
                    )
            if e["type"] == "program.result":
                assert not e["lost"] and not e["dropped"]
                if e["program"] == "CheckRows":
                    assert e["probe_complete"]
                    counts = e["value"]
        elapsed = perf_counter_ns() - start
        assert (
            e["type"] == "inference.complete"
            and e["mode_revision"] == first["mode"]["revision"]
        )
        assert len(ids) == e["usage"]["completion_tokens"]
        stats = e["execution"]
        info = stats.get("sample_policy")
        if counts:
            assert (
                counts["rows"]
                == stats["row_probe"]["rows"]
                == sum(counts["gap"].values())
            )
            assert counts["rows"] == sum(w for _, w, _, _ in rounds) + 1
            emit(label=label + "-probe", counts=counts)
        if info:
            assert info["rows"] - info["heads"] == sum(w - 1 for _, w, _, _ in rounds)
            if info["reused"]:
                assert info["compile_us"] == info["load_us"] == 0
        emit(
            label=label,
            mode=first["mode"]["ref"],
            programs=first["programs"],
            ids=ids,
            rounds=rounds,
            elapsed_ns=elapsed,
            run_us=e["run_us"],
            usage=e["usage"],
            execution=stats,
        )
        return (ids, rounds), info, e["usage"]

    def run(label, name, **opts):
        return consume(label, begin(name, **opts))

    if composition:
        for temp in (0, 0.7):
            a = run("observer-a", "ObservedStaged", temp=temp)
            b = run("observer-b", "ObservedFused", temp=temp)
            assert a[0] == b[0] and b[1] and not a[1]
        overhead = (
            run("overhead", "Combined", prompt=" test", limit=1)[2]["prompt_tokens"] - 1
        )
        # Leave exactly three output positions and the runner's final reserved slot.
        prompt = " test" * (4096 - overhead - 4)
        a = run("tail-a", "Staged", prompt=prompt)
        b = run("tail-b", "Combined", prompt=prompt)
        assert a[2]["total_tokens"] == b[2]["total_tokens"] == 4095 and a[0] == b[0]
        return

    for name, hit in [("Combined", False), ("Generated", False), ("Combined", True)]:
        assert run("alternate", name)[1]["reused"] == hit
    assert run("first", "Combined", limit=1)[1]["rows"] == 1
    assert not run("ordinary", "Single", limit=8)[0][1]
    # The ordinary arm saved a different kind of checkpoint. Establish a
    # speculative checkpoint before isolating a routing change.
    run("prefix-prime", "Combined", limit=8)
    for name, hit in [
        ("Combined", True),
        ("Ranked", False),
        ("Ranked", True),
        ("Combined", False),
    ]:
        usage = run("prefix", name, limit=8)[2]
        assert usage["cached_tokens"] == (usage["prompt_tokens"] if hit else 0), usage

    # The staged and generated arms use identical score transforms and draws.
    for left, right in [("Staged", "Combined"), ("Dynamic", "Generated")]:
        for temp in [0, 0.7]:
            prime = [run("prime", name, temp=temp)[0] for name in [left, right]]
            assert prime[0] == prime[1], (left, temp, prime)
            # Both execution orders, twice, to expose order-dependent cache changes.
            for i in range(4):
                for name in [left, right][:: 1 if i % 2 == 0 else -1]:
                    result, info, usage = run(
                        f"pair-{left}-{temp}-{i}", name, temp=temp
                    )
                    assert (
                        result == prime[0]
                        and usage["cached_tokens"] == usage["prompt_tokens"]
                    )
                    assert bool(info) == (name == right)

    # Preserve the queued request across mode retirement and an interrupted predecessor.
    old = c.register(dict(PROGRAMS["Fused"], name="Pinned"))["ref"]
    pins["PinnedMode"] = c.publish("PinnedMode", ["Trace", "Scale", old])["ref"]
    current = begin("Generated", limit=1024)
    for e in current:
        if e["type"] == "program.event" and e["channel"] == "token":
            break
    queued = begin("PinnedMode", limit=8)
    first = next(queued)
    c.unload("modes", pins["PinnedMode"])
    c.unload("programs", old)
    current.close()
    from itertools import chain

    held = consume("retired", chain([first], queued))
    assert held[0] == run("restored", "Combined", limit=8)[0]

    for label, limit in [("long", 64), ("single", 1)]:
        for i in range(3):
            for name in ("host", "device"):
                data = dict(
                    model="q4",
                    messages=[
                        dict(role="user", content="Report whether the check passed.")
                    ],
                    reasoning_effort="none",
                    temperature=0,
                    seed=42,
                    max_tokens=limit,
                    decoding_profile=label + name,
                )
                req = urllib.request.Request(
                    BASE + "/v1/chat/completions",
                    json.dumps(data).encode(),
                    {
                        "Content-Type": "application/json",
                        "Authorization": "Bearer " + token,
                    },
                )
                start = perf_counter_ns()
                with urllib.request.urlopen(req, timeout=120) as response:
                    choice = json.load(response)["choices"][0]
                content = choice["message"]["content"]
                assert choice["finish_reason"] == "stop" and content in (
                    WORDS if limit > 1 else ["A"]
                )
                if name == "host":
                    expected = content
                else:
                    assert content == expected
                emit(
                    label=label,
                    name=name,
                    trial=i,
                    content=content,
                    elapsed_ns=perf_counter_ns() - start,
                )


def main(policy):
    assert policy in ("graph", "direct")
    with TemporaryDirectory() as tmp:
        token = secrets.token_hex()
        key = hashlib.sha256(token.encode()).hexdigest()
        access = Path(tmp) / "access.json"
        access.write_text(json.dumps(dict(operators=[key], clients={}, capacity=32)))
        profiles = Path(tmp) / "profiles.json"
        entries = {}
        for label, words in [("long", WORDS), ("single", ["A"])]:
            entries[label + "host"] = dict(outputs=words)
            entries[label + "device"] = dict(
                outputs=words, sampler=PROGRAMS["Grammar"]["artifact"]
            )
        # DC-015 upper bound on charged bytes and edge insertions.
        lengths = [len(w.encode()) for e in entries.values() for w in e["outputs"]]
        budget = sum(n * (n + 1) * (n + 2) // 6 + n * (n + 1) // 2 for n in lengths)
        profiles.write_text(
            json.dumps(
                dict(
                    model="q4",
                    max_work=budget,
                    max_pinned_profiles=len(entries),
                    access={key: list(entries)},
                    profiles=entries,
                )
            )
        )
        c = Client(BASE, token, timeout=120)
        args = [
            "target/release/lunatic-local",
            "serve",
            "../q4",
            "--draft",
            "../draft",
            "--ctx",
            "4096",
            "--chunk",
            "512",
            "--slots",
            "1",
            "--host",
            "127.0.0.1",
            "--port",
            "18828",
            "--inference-access",
            str(access),
            "--decoding-profiles",
            str(profiles),
        ]
        proc = subprocess.Popen(
            args,
            env={"Q4_NO_GRAPH": "1"} if policy == "direct" else {},
            stdout=sys.stderr,
        )
        try:
            while proc.poll() is None:
                try:
                    c.programs()
                except TransportError:
                    sleep(0.2)
                    continue
                check(c, token)
                return
            raise RuntimeError(f"server exited {proc.returncode}")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=30)


if __name__ == "__main__":
    main(sys.argv[1])
