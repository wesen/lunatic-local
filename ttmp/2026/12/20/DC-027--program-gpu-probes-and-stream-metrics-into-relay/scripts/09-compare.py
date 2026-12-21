"""Reconcile DC-027 per-call records and summarize matched warm pairs."""
from pathlib import Path
from statistics import median
import json

HERE = Path(__file__).resolve().parent


def read(name, full):
    rows = [json.loads(line) for line in (HERE / name).read_text().splitlines()]
    by_label = {r["label"]: r for r in rows}
    assert len(rows) == len(by_label)
    if not full:
        assert "error" in by_label.pop("native-greedy-rejected")
        by_label.pop("disconnect")
    return by_label


def identity(r):
    return tuple(r[k] for k in ["tokens", "rounds", "finish", "usage"])


def compare(records, policy, full):
    print(policy, len(records), "complete calls", "all details" if full else "plus one unsupported head and one disconnect")
    assert (list(records.values())[-1]["execution"]["replays"] > 0) == (policy == "graph")
    for label, rec in records.items():
        assert len(rec["tokens"]) == rec["usage"]["completion_tokens"]
        if rec["result"] is None:
            continue
        stats = rec["execution"]["row_probe"]
        result = rec["result"]
        singles = len(rec["tokens"]) - sum(callbacks for _, _, _, callbacks in rec["rounds"])
        assert stats["heads"] == singles + len(rec["rounds"]), label
        assert stats["rows"] == singles + sum(width for _, width, _, _ in rec["rounds"]), label
        assert stats["rows"] == result["value"]["rows"] == sum(result["value"]["gap"].values())
        assert result["probe_complete"] and not any(result[k] for k in ("device_lost", "lost", "saturated", "dropped"))
        if label in {"warm-A", "warm-B", "reuse-A", "republish", "after-cancel", "native-observed", "seeded"}:
            print(label, result["revision"], stats["reused"], stats["compile_us"], stats["load_us"],
                  stats["heads"], result["value"], "details", len(rec["details"]))
        if full:
            assert len(rec["details"]) == stats["rows"]
            assert sum(gap < 0.25 for _, _, gap in rec["details"]) == result["value"]["gap"]["0"]
            assert sum(gap >= 1 for _, _, gap in rec["details"]) == result["value"]["gap"]["2"]
    if full:
        details = records["prime-Detail"]["details"]
        gaps = [gap for _, _, gap in details]
        print("one request gaps min/median/max", min(gaps), median(gaps), max(gaps))
        print("first projection", details[0], "first verification", details[1:5])
    for name in (["Detail"] if full else ["Count", "Detail"]):
        pairs = [(records[f"pair-{name}-{i}-Control"], records[f"pair-{name}-{i}-{name}"]) for i in range(6)]
        arms = list(zip(*pairs))
        for control, observed in pairs:
            assert identity(control) == identity(observed)
            assert len(control["tokens"]) == 32
            assert control["usage"]["cached_tokens"] == control["usage"]["prompt_tokens"]
            assert not any(r["execution"]["captured_variants"] for r in (control, observed))
            assert observed["execution"]["row_probe"]["reused"]
        print(name, "control, observed. Paired medians in us, aggregate tokens/s")
        for clock in ["run_us", "elapsed_us"]:
            deltas = [b[clock] - a[clock] for a, b in pairs]
            rates = [1e6 * sum(len(r["tokens"]) for r in arm) / sum(r[clock] for r in arm) for arm in arms]
            print(clock, [median(r[clock] for r in arm) for arm in arms],
                  "delta min/median/max", min(deltas), median(deltas), max(deltas),
                  "rates", [round(v, 2) for v in rates], "rate change %", round(100*(rates[1]/rates[0]-1), 2))
        print("first delivery event median us", [median(r["token_us"][0] for r in arm) for arm in arms],
              "final readback median us", median(r["execution"]["row_probe"]["readback_us"] for r in arms[1]))


def verify(graph_name, direct_name, full=False):
    graph = read(graph_name, full)
    direct = read(direct_name, full)
    compare(graph, "graph", full)
    compare(direct, "direct", full)
    assert graph.keys() == direct.keys()
    for k, a in graph.items():
        b = direct[k]
        assert identity(a) == identity(b), k
        assert a["programs"] == b["programs"] and a["mode"] == b["mode"], k
        assert a["details"] == b["details"], k
        if a["result"]:
            assert a["result"]["value"] == b["result"]["value"], k
    print("graph and direct agree on IDs, rounds, usage, finish, pinned programs, details and counts")


if __name__ == "__main__":
    verify("06-graph.jsonl", "07-direct.jsonl")
    verify("13-all-graph.jsonl", "14-all-direct.jsonl", full=True)
