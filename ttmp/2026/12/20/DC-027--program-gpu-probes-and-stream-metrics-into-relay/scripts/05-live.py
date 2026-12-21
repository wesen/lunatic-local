"""From Spark checkout root, run graph and direct separately, then compare files."""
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


def emit(**fields):
    print(json.dumps(fields, separators=(",", ":")), flush=True)


def qualify(c, all_details):
    doc = json.loads((HERE / ("12-all.json" if all_details else "04-live.json")).read_text())
    pins = c.install(doc)

    def begin(mode, n=32, temp=0, warm=False):
        start = perf_counter_ns()
        stream = (c.warmup if warm else c.infer)(
            mode=pins[mode], input=PROMPT, max_tokens=n, temperature=temp, seed=42)
        first = next(stream)
        assert first["mode"]["ref"] == pins[mode], first
        return start, first, stream

    def run(label, mode, **kwargs):
        start, first, stream = begin(mode, **kwargs)
        tokens, rounds, details, token_us = [], [], [], []
        result = None
        for e in stream:
            if e["type"] == "program.event":
                v = e["value"]
                if e["channel"] == "token":
                    assert v["i"] == len(tokens)
                    tokens.append(int(v["id"]))
                    token_us.append((perf_counter_ns() - start) // 1000)
                elif e["channel"] == "round":
                    rounds.append([int(v[k]) for k in ("position", "width", "matched", "callbacks")])
                elif e["channel"] == "closeChoice":
                    p, = first["probes"]
                    assert (e["revision"], e["program"]) == (p["revision"], p["program"])
                    assert 0 <= v["gap"] < p["threshold"] and set(v) == {"head", "row", "gap"}
                    details.append([int(v["head"]), int(v["row"]), v["gap"]])
            elif e["type"] == "program.result":
                assert not (e["lost"] or e["dropped"] or e["saturated"]), e
                if "probe" in e:
                    assert first["probes"] == [e["probe"]]
                    assert e["probe_complete"] and not e["device_lost"], e
                    result = e
        elapsed = (perf_counter_ns() - start) // 1000
        assert e["type"] == "inference.complete" and e["mode_revision"] == first["mode"]["revision"]
        retained = c.invocation(e["id"])
        assert retained["complete"] == e
        info = e["execution"].get("row_probe")
        assert bool(info) == bool(first["probes"]) == bool(result) == (mode not in {"Control", "Native"})
        if result:
            assert result in retained["results"]
            value = result["value"]
            assert info["revision"] == result["revision"] == result["probe"]["revision"]
            assert info["rows"] == value["rows"] == sum(value["gap"].values())
            assert info["rows"] - info["heads"] == sum(w - 1 for _, w, _, _ in rounds)
            if all_details:
                # 1e39 exceeds twice the maximum finite FP32 magnitude.
                assert result["probe"]["threshold"] == 1e39
                assert len(details) == value["rows"]
                assert sum(v[2] < 0.25 for v in details) == value["gap"]["0"]
                assert sum(v[2] >= 1 for v in details) == value["gap"]["2"]
            else:
                assert len(details) == (value["gap"]["0"] if result["probe"]["channel"] else 0)
            assert details == sorted(details) and len({tuple(v[:2]) for v in details}) == len(details)
            if result["program"] == "Tie":
                assert value["gap"]["0"] == value["rows"]
                widths = [1, *[w for _, w, _, _ in rounds]] if rounds else [1] * len(tokens)
                assert details == [[h, r, 0.] for h, w in enumerate(widths) for r in range(w)]
            if info["reused"]:
                assert info["compile_us"] == info["load_us"] == 0
        assert len(tokens) == e["usage"]["completion_tokens"], (len(tokens), e)
        emit(label=label, mode=first["mode"]["ref"], programs=first["programs"],
             tokens=tokens, rounds=rounds, token_us=token_us, elapsed_us=elapsed,
             queue_us=e["queue_us"], run_us=e["run_us"], usage=e["usage"],
             finish=e["finish_reason"], execution=e["execution"], result=result, details=details)
        return (tokens, rounds), result, info

    def paired(variant, reference=None):
        # DC-024 paired protocol, three AB and three BA after priming both.
        pair = ["Control", variant]
        name = "prime-" if all_details else f"prime-{variant}-"
        sequence, _, _ = run(name + "Control", "Control", warm=True)
        observed, totals, _ = run(name + variant, variant, warm=True)
        assert observed == sequence
        if reference:
            assert (sequence, totals["value"]) == reference
        for i in range(6):
            for member in pair[::1 if i % 2 == 0 else -1]:
                result, probe, info = run(f"pair-{variant}-{i}-{member}", member)
                assert result == sequence
                if probe:
                    assert info["reused"] and probe["value"] == totals["value"]

    if all_details:
        return paired("Detail")

    # Same observer shape with identity and zero factors. A second publication
    # gets new references and the same code key.
    a, r, _ = run("warm-A", "Detail", warm=True)
    b, _, _ = run("warm-B", "AllTies", warm=True)
    a2, r2, info = run("reuse-A", "Detail")
    assert a == b == a2 and r["value"] == r2["value"] and info["reused"]
    program = next(p for p in doc["programs"] if p["name"] == "Margins")
    new = c.register(program)
    pins["Detail"] = c.publish("Detail", ["Trace", "ProjectScores", new["ref"]])["ref"]
    a3, r3, info = run("republish", "Detail")
    assert info["reused"] and r3["revision"] != r["revision"] and r3["value"] == r["value"] and a == a3
    assert run("control", "Control")[0] == a
    assert run("one", "AllTies", n=1)[2]["rows"] == 1
    assert run("plain", "Single", n=8)[2]["rows"] == 8
    assert run("seeded", "Detail", temp=0.7)[0] == run("seeded-control", "Control", temp=0.7)[0]

    # The same observer is valid on a native sampled head and unsupported
    # on the fused native greedy head. The stream masks worker diagnostics.
    native = run("native-control", "Native", temp=0.7)
    observed = run("native-observed", "NativeDetail", temp=0.7)
    assert observed[0] == native[0]
    try:
        list(c.infer(mode=pins["NativeDetail"], input=PROMPT, max_tokens=1, temperature=0, seed=42))
    except RuntimeError as error:
        assert "generation did not finish" in str(error) or "materialized target scores" in str(error)
        emit(label="native-greedy-rejected", mode=pins["NativeDetail"], error=str(error))
    else:
        raise AssertionError("fused greedy probe was silently accepted")

    _, first, stream = begin("AllTies", n=1024)
    for e in stream:
        if e.get("channel") == "token":
            break
    else:
        raise AssertionError("no delivery before disconnect")
    stream.close()
    emit(label="disconnect", mode=first["mode"]["ref"])
    assert run("after-cancel", "Detail", n=1)[2]["rows"] == 1

    for variant in ("Count", "Detail"):
        paired(variant, (a, r["value"]))


def main(policy, all_details):
    assert policy in ("graph", "direct")
    with TemporaryDirectory() as tmp:
        token = secrets.token_hex()
        access = Path(tmp) / "access.json"
        access.write_text(json.dumps(dict(operators=[hashlib.sha256(token.encode()).hexdigest()],
                                          clients={}, capacity=32)))
        c = Client("http://127.0.0.1:18827", token, timeout=120)
        args = ["target/release/lunatic-local", "serve", "../q4", "--draft", "../draft",
                "--ctx", "4096", "--chunk", "512", "--slots", "1",
                "--host", "127.0.0.1", "--port", "18827", "--inference-access", str(access)]
        proc = subprocess.Popen(args, env={"Q4_NO_GRAPH": "1"} if policy == "direct" else {},
                                stdout=sys.stderr)
        try:
            while proc.poll() is None:
                try:
                    c.programs()
                except TransportError:
                    sleep(.2)
                    continue
                qualify(c, all_details)
                return
            raise RuntimeError(f"server exited {proc.returncode}")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=30)


if __name__ == "__main__":
    assert sys.argv[2:] in ([], ["--all-details"])
    main(sys.argv[1], bool(sys.argv[2:]))
