"""Run from the repository root after building replay and feedback (see diary)."""
import json
from pathlib import Path
from subprocess import run
from tempfile import TemporaryDirectory


compiler = Path("tools/decoding-compiler")
examples = Path("target/debug/examples")
rows = [
    {"position": 38, "width": 8, "matched": 0, "elapsed_us": 30000},
    {"position": 39, "width": 4, "matched": 2, "elapsed_us": 24000},
]


def definitions(name):
    source = compiler / "programs" / f"{name}.inference"
    cmd = ["node", compiler / "inference.mjs", source]
    doc = json.loads(run(cmd, capture_output=True, check=True).stdout)
    return {p["name"]: p["artifact"] for p in doc["programs"]}


def replay(artifact, rounds=(), rejected=False):
    path.write_text(json.dumps(artifact))
    trace = "TRACE " + json.dumps({"rounds": rounds})
    result = run([examples / "replay", path], input=trace, capture_output=True, text=True)
    if rejected:
        assert result.returncode != 0 and "has no field missing" in result.stderr, result.stderr
        return
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout)


with TemporaryDirectory() as folder:
    path = Path(folder) / "program.json"
    code = definitions("code")
    for artifact in code.values():
        replay(artifact)
    print("admitted", *code.keys())
    metrics = code["AcceptanceMetrics"]
    stats = replay(metrics, rows)
    assert stats["calls"] == 2 and stats["dropped"] == 0
    assert stats["generated"] == stats["queued"] == 1 and stats["lost"] == 0
    assert stats["counts"] == {
        "evaluated": {"0": 12}, "accepted": {"0": 2},
        "latency_by_width[8]": {"30000": 1}, "latency_by_width[4]": {"24000": 1},
    }
    print("one event", stats["counts"])
    first_read = next(i["op"]["field"] for i in metrics["code"] if "field" in i["op"])
    first_read[1] = "missing"
    replay(metrics, rejected=True)
    print("loader rejected forged field")

    path.write_text(json.dumps(definitions("feedback")["Feedback"]))
    log, = Path("ttmp/2026/12/19").glob("DC-001*/scripts/dc1-qual.log")
    with log.open() as inp:
        result = run([examples / "feedback", path], stdin=inp, capture_output=True, text=True, check=True)
    print(result.stdout, end="")
