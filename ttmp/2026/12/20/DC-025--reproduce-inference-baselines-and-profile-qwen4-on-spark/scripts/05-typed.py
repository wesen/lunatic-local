"""Run under tmux on the isolated Spark, with DC-024 and DC-011 fixtures staged."""
from contextlib import contextmanager
from hashlib import sha256
import json
from pathlib import Path
import secrets
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import perf_counter_ns, sleep

sys.path.insert(0, "tools/decoding-compiler")
from infer import Client, TransportError
import paired

PORT = 18825
BASE = f"http://127.0.0.1:{PORT}"
HERE = Path(__file__).resolve().parent
FIXTURE, = Path("ttmp/2026/12/20").glob("DC-024*/scripts/05-live.json")


def record(**fields):
    print(json.dumps(fields, separators=(",", ":")), flush=True)


@contextmanager
def serve(ctx):
    with TemporaryDirectory() as tmp:
        token = secrets.token_hex()
        access = Path(tmp) / "access.json"
        access.write_text(json.dumps(dict(operators=[sha256(token.encode()).hexdigest()],
                                          clients={}, capacity=32)))
        c = Client(BASE, token, timeout=120)
        cmd = ["target/release/lunatic-local", "serve", "../q4", "--draft", "../draft",
               "--ctx", str(ctx), "--chunk", "512", "--slots", "1", "--host", "127.0.0.1",
               "--port", str(PORT), "--inference-access"]
        proc = subprocess.Popen([*cmd, str(access)], env={}, stdout=sys.stderr)
        try:
            while proc.poll() is None:
                try:
                    c.programs()
                except TransportError:
                    sleep(.2)
                    continue
                pins = c.install(paired.read(FIXTURE))
                record(kind="manifest", argv=cmd, pins=pins, fixture=paired.digest(FIXTURE),
                       executable=paired.digest(Path(cmd[0])), schedule=paired.digest(Path("schedule.json")))
                yield c, pins, token
                return
            raise RuntimeError("server failed to start")
        finally:
            if proc.poll() is None:
                proc.terminate()
                proc.wait(timeout=30)


def capture(c, body):
    start = perf_counter_ns()
    tokens, rounds, lost, deltas, results, calls = [], [], 0, {}, [], []
    first_text = first_code = None
    text = sha256()
    for e in c.infer(**body):
        elapsed = (perf_counter_ns() - start) // 1000
        typ = e["type"]
        if typ == "inference.start":
            if e["mode"]["ref"] != body["mode"]:
                raise ValueError("wrong mode revision")
        elif typ == "program.event":
            v = e["value"]
            if e["channel"] == "token":
                if v["i"] != len(tokens):
                    lost += 1
                tokens.append(int(v["id"]))
            elif e["channel"] == "round":
                rounds.append([int(v[k]) for k in ("position", "width", "matched", "callbacks")])
        elif typ == "program.result":
            lost += e["lost"] + e["dropped"]
            results.append(e)
        elif typ == "tool.delta":
            d = deltas.setdefault(e["call_id"], {"times": [], "text": ""})
            d["times"].append(elapsed)
            d["text"] += e["text"]
            if first_code is None and "<!doctype html" in d["text"].lower():
                first_code = elapsed
        elif typ == "text.delta":
            if first_text is None and e["text"].strip():
                first_text = elapsed
            text.update(e["text"].encode())
        elif typ == "tool.call":
            calls.append(dict(name=e["name"], us=elapsed, arguments=e["arguments"]))
    if e["type"] != "inference.complete":
        raise ValueError("incomplete invocation")
    return dict(tokens=tokens, rounds=rounds, usage=e["usage"], finish=e["finish_reason"],
                elapsed_us=elapsed, run_us=e["run_us"], queue_us=e["queue_us"],
                execution=e["execution"], lost=lost, results=results, calls=calls,
                complete_ids=bool(results) and not lost and len(tokens) == e["usage"]["completion_tokens"],
                tool_delta_us=[d["times"] for d in deltas.values()], first_code_us=first_code,
                first_text_us=first_text, digest=text.hexdigest())


def order(design):
    arms = ["Program", "Identity", "Scaled"]
    for family in design["families"]:
        for phase, seq in [("forward", arms), ("reverse", reversed(arms))]:
            for arm in seq:
                yield family["test"], phase, family["family"], arm
        arms = arms[1:] + arms[:1]


def mixed():
    qs = paired.questions(Path("dc11-questions.jsonl"))
    design = paired.read(Path("schedule.json"))
    if json.loads(json.dumps(paired.freeze(qs))) != design:
        raise ValueError("unexpected schedule")
    with serve(4096) as (c, pins, _):
        # Use both directions of each cyclic permutation, as in the historical run.
        for qid, phase, family, arm in order(design):
            prompt = qs[qid]["turns"][0]
            body = dict(mode=pins[arm], input=prompt, temperature=0, max_tokens=64, seed=42)
            for prime in (True, False):
                record(kind="mixed", id=qid, phase=phase, family=family, arm=arm, prime=prime,
                       prompt_hash=sha256(prompt.encode()).hexdigest(), **capture(c, body))


def relay(live):
    # Three model calls can each use the Workbench's 8,192-token budget within a turn.
    # Reserve the fourth budget for the tool catalog and first-turn transcript.
    with serve(32768) as (c, pins, token):
        if live:
            subprocess.run(["/usr/local/bin/node", str(HERE / "06-relay.mjs"), BASE, pins["Greedy"]],
                           input=token, text=True, check=True, env={})
            return
        for line in Path("relay.jsonl").read_text().splitlines():
            row = json.loads(line)
            if row["kind"] == "call":
                data = capture(c, row["body"])
                record(kind="replay", turn=row["turn"], index=row["index"], **data)


if __name__ == "__main__":
    {"mixed": mixed, "relay": lambda: relay(True), "replay": lambda: relay(False)}[sys.argv[1]]()
