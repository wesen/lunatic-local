"""Recompute the DC-024 report from 06-live.py and the Rust CUDA test log."""
from pathlib import Path
from statistics import median, quantiles
import json
import re

HERE = Path(__file__).parent


def fingerprint(r):
    return (r["tokens"], r["rounds"], r["usage"], r["finish"])


def metrics(rows):
    # Client times are arrival of delivery_id, including batching in SSE.
    gaps = [t - s for r in rows for s, t in zip(r["token_us"], r["token_us"][1:])]
    return [round(median(d), 2) for d in (
        [r["queue_us"] for r in rows],
        [r["token_us"][0] for r in rows],
        gaps,
        [quantiles(gaps, n=10, method="inclusive")[8]],
        [r["run_us"] for r in rows],
        [len(r["tokens"]) * 1e6 / r["elapsed_us"] for r in rows])]


def analyze(policy):
    rows = [json.loads(line) for line in (HERE / f"{policy}.jsonl").read_text().splitlines()]
    disconnect = [r for r in rows if r["label"] == "disconnect"]
    rows = [r for r in rows if r["label"] != "disconnect"]
    assert len(disconnect) == 1 and len(rows) == 17 + 4 * (2 + 2 * 6)
    print(policy, len(rows), "complete + one deliberate disconnect")
    assert all(len(r["tokens"]) == r["usage"]["completion_tokens"] for r in rows)
    print("switch: mode reused compile_us load_us capture_instantiate_us upload_sync_us bytes heads rows captures replays evictions")
    for r in rows[:5]:
        s = r["execution"]
        m = s["logit_map"]
        print(r["mode"], *(m[k] for k in ["reused", "compile_us", "load_us",
             "capture_instantiate_us", "upload_sync_us", "cubin_bytes", "heads", "rows"]),
              s["captures"], s["replays"], s["evictions"])
    assert [r["execution"]["logit_map"]["reused"] for r in rows[:5]] == [False, False, True, False, False]
    assert fingerprint(rows[0])[:2] == fingerprint(rows[2])[:2]
    assert rows[0]["tokens"] != rows[1]["tokens"]
    assert fingerprint(rows[1]) == fingerprint(rows[4])
    assert rows[2]["execution"]["captures"] == rows[1]["execution"]["captures"]
    assert (rows[-1]["execution"]["replays"] > 0) == (policy == "graph")
    for r in rows:
        m = r["execution"].get("logit_map")
        if m:
            assert m["rows"] - m["heads"] == sum(w - 1 for _, w, _, _ in r["rounds"])
            # First draw and any ordinary tail each deliver exactly one token.
            singles = len(r["tokens"]) - sum(z[3] for z in r["rounds"])
            assert singles >= 1 and m["heads"] == singles + len(r["rounds"]), r["label"]
        if r["rounds"]:
            assert r["rounds"][0][0] == r["usage"]["prompt_tokens"]
            for a, b in zip(r["rounds"], r["rounds"][1:]):
                assert a[0] + a[2] + 1 == b[0]
    special = {r["label"]: r for r in rows[:17]}
    assert special["queued"]["mode"] == disconnect[0]["queued"]
    assert disconnect[0]["retired"] in special["queued"]["programs"]
    assert special["queued"]["tokens"] != special["replacement"]["tokens"]
    assert special["republished"]["execution"]["logit_map"]["reused"]
    assert special["republished"]["programs"] != special["replacement"]["programs"]
    assert fingerprint(special["replacement"]) == fingerprint(special["republished"])
    assert special["tail"]["usage"]["total_tokens"] == 4095
    assert special["first"]["execution"]["logit_map"]["rows"] == 1
    assert special["ordinary"]["execution"]["logit_map"]["rows"] == 8
    assert special["observer-hit"]["execution"]["logit_map"]["reused"]
    print("queued_us", special["queued"]["queue_us"])
    for label in ["first", "ordinary", "flat", "tail", "queued", "replacement", "seeded", "seeded-control"]:
        r = special[label]
        print(label, r["mode"], r["tokens"][:8], len(r["rounds"]), "rounds")
    print("pair medians in order: queue_us first_event_us gap_us gap_p90_us run_us client_tokens_per_s")
    for name in ["Greedy", "Identity", "Scaled", "Half"]:
        panel = [r for r in rows if r["label"].startswith("pair-" + name + "-")]
        control = [r for r in panel if r["mode"].startswith("Program@")]
        variant = [r for r in panel if not r["mode"].startswith("Program@")]
        assert len(control) == len(variant) == 6
        assert all(r["usage"] == dict(prompt_tokens=43, cached_tokens=43, completion_tokens=32,
                   total_tokens=75) and not r["execution"]["captured_variants"] for r in panel)
        delta, mismatches = [], 0
        for a, b in zip(control, variant):
            assert a["label"] == b["label"]
            mismatches += fingerprint(a) != fingerprint(b)
            delta.append(b["run_us"] - a["run_us"])
        if name in ("Identity", "Scaled", "Greedy"):
            assert mismatches == 0
        print("Program", metrics(control), name, metrics(variant))
        print("mismatches", mismatches, "paired run_us min/median/max", min(delta), median(delta), max(delta))
    return rows


def compare():
    g = analyze("graph")
    d = analyze("direct")
    for x, y in zip(g, d):
        assert (x["label"], x["mode"], x["programs"]) == (y["label"], y["mode"], y["programs"])
        for key in ("revision", "reused", "heads", "rows"):
            assert x["execution"].get("logit_map", {}).get(key) == y["execution"].get("logit_map", {}).get(key)
    diffs = [x["label"] for x, y in zip(g, d) if fingerprint(x) != fingerprint(y)]
    print("graph/direct mismatches", len(diffs), diffs)
    print("isolated GPU events: rows graph Q1/median/Q3 us")
    log = (HERE / "08-device.txt").read_text()
    samples = re.findall(r"rows=(\d+) vocab=248320 graph=(\w+) us=(\[.*?\])", log)
    assert len(samples) == 10
    for width, graph, values in samples:
        v = sorted(json.loads(values))
        assert len(v) == 31
        print(width, graph, v[7], v[15], v[23])
    assert not diffs


if __name__ == "__main__":
    compare()
