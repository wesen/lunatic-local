"""Run from the Spark checkout root with the two sibling HF model folders."""
import hashlib
import json
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep

sys.path.insert(0, "tools/decoding-compiler")
from infer import Client, TransportError

HERE = Path(__file__).parent
PROMPT = "List every integer from 100 through 200 in order, separated by spaces."
CTX = 4096


def emit(**fields):
    print(json.dumps(fields, separators=(",", ":")), flush=True)


def qualify(c):
    doc = json.loads((HERE / "05-live.json").read_text())
    by_name = {p["name"]: p for p in doc["programs"]}
    pins = c.install(doc)

    def begin(name, n=32, temp=0, prompt=PROMPT, warm=False):
        start = perf_counter_ns()
        stream = (c.warmup if warm else c.infer)(
            mode=pins[name], input=prompt, max_tokens=n, temperature=temp, seed=42)
        first = next(stream)
        assert first["mode"]["ref"] == pins[name], first
        return start, first, stream

    def consume(label, request):
        start, first, stream = request
        tokens, rounds, timestamps = [], [], []
        for e in stream:
            if e["type"] == "program.event":
                v = e["value"]
                if e["channel"] == "token":
                    assert v["i"] == len(tokens)
                    tokens.append(int(v["id"]))
                    timestamps.append((perf_counter_ns() - start) // 1000)
                elif e["channel"] == "round":
                    rounds.append([int(v[k]) for k in ("position", "width", "matched", "callbacks")])
            if e["type"] == "program.result":
                assert not e["lost"] and not e["dropped"], e
        elapsed = (perf_counter_ns() - start) // 1000
        assert e["type"] == "inference.complete"
        assert e["mode_revision"] == first["mode"]["revision"]
        assert c.invocation(e["id"])["complete"] == e
        stats = e["execution"]
        info = stats.get("logit_map")
        maps = [r for r in first["programs"] if r.startswith(("BoundScores", "Scale", "Pinned"))]
        assert bool(maps) == bool(info), (first, stats)
        if info:
            assert int(maps[0].split("@")[1]) == info["revision"]
            assert info["rows"] - info["heads"] == sum(w - 1 for _, w, _, _ in rounds)
            if info["reused"]:
                assert info["compile_us"] == info["load_us"] == 0
        assert len(tokens) == e["usage"]["completion_tokens"], (len(tokens), e)
        emit(label=label, mode=first["mode"]["ref"], programs=first["programs"],
             tokens=tokens, rounds=rounds, token_us=timestamps, elapsed_us=elapsed,
             queue_us=e["queue_us"], run_us=e["run_us"], usage=e["usage"],
             finish=e["finish_reason"], execution=stats)
        return info, tokens, rounds, e

    def run(label, name, **kwargs):
        return consume(label, begin(name, **kwargs))

    for i, (mode, hit) in enumerate(zip(
            ["Half", "Quarter", "Half", "Identity", "Quarter"],
            [False, False, True, False, False])):
        m, ids, rounds, e = run(f"switch{i}", mode, warm=i < 2)
        assert m["reused"] == hit and rounds and m["heads"] == len(rounds) + 1
    run("observer", "Observed")
    assert run("observer-hit", "Half")[0]["reused"]
    assert run("first", "Half", n=1)[0]["rows"] == 1
    m, ids, rounds, _ = run("ordinary", "Single", n=8)
    assert m["rows"] == m["heads"] == len(ids) == 8 and not rounds
    run("flat", "Flat", n=8)
    run("seeded", "Scaled", temp=0.7)
    run("seeded-control", "Program", temp=0.7)
    # Establish the template overhead with the same repeated token as the tail.
    _, _, _, trial = run("template", "Identity", prompt=" test", n=1)
    extra = CTX - trial["usage"]["prompt_tokens"] - 1 - 3
    _, _, _, end = run("tail", "Identity", prompt=" test" * (extra + 1))
    assert end["usage"]["total_tokens"] == CTX - 1, end["usage"]

    # Hold the worker past admission, retire the old mode and definition,
    # then close the blocking stream during generation.
    def publish(key):
        p = c.register(dict(by_name[key], name="Pinned"))["ref"]
        pins["Switch"] = c.publish("Switch", ["Trace", p])["ref"]
        return pins["Switch"], p

    old, p = publish("BoundScores")
    _, first, stream = begin("Identity", n=1024)
    for e in stream:
        if e["type"] == "program.event" and e["channel"] == "token":
            break
    else:
        raise AssertionError("no delivery before disconnect")
    queued = begin("Switch", n=8)
    publish("Scale__2")
    c.unload("modes", old)
    c.unload("programs", p)
    stream.close()
    emit(label="disconnect", mode=first["mode"]["ref"], queued=old, retired=p)
    _, before, _, _ = consume("queued", queued)
    _, after, _, _ = run("replacement", "Switch", n=8)
    assert before != after
    publish("Scale__2")
    assert run("republished", "Switch", n=8)[0]["reused"]

    # Prime each pair before timing. Equal numbers of AB and BA runs.
    for name in ["Greedy", "Identity", "Scaled", "Half"]:
        pair = ["Program", name]
        for member in pair:
            run(f"prime-{name}", member, warm=True)
        for i in range(6):
            for member in pair[::1 if i % 2 == 0 else -1]:
                m, _, _, _ = run(f"pair-{name}-{i}", member)
                assert not m or m["reused"]


def main(policy):
    assert policy in ("graph", "direct")
    with TemporaryDirectory() as tmp:
        token = secrets.token_hex()
        access = Path(tmp) / "access.json"
        access.write_text(json.dumps(dict(operators=[hashlib.sha256(token.encode()).hexdigest()],
                                          clients={}, capacity=32)))
        c = Client("http://127.0.0.1:18824", token, timeout=120)
        args = ["target/release/lunatic-local", "serve", "../q4", "--draft", "../draft",
                "--ctx", str(CTX), "--chunk", "512", "--slots", "1",
                "--host", "127.0.0.1", "--port", "18824", "--inference-access", str(access)]
        proc = subprocess.Popen(args, env={"Q4_NO_GRAPH": "1"} if policy == "direct" else {},
                                stdout=sys.stderr)
        try:
            while proc.poll() is None:
                try:
                    c.programs()
                except TransportError:
                    sleep(.2)
                    continue
                qualify(c)
                return
            raise RuntimeError(f"server exited {proc.returncode}")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=30)


if __name__ == "__main__":
    main(sys.argv[1])
