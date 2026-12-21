"""Check saved policy records, then report like-for-like rates."""

from pathlib import Path
from statistics import median
import json
import sys

folder = Path(sys.argv[1]) if len(sys.argv) > 1 else Path(__file__).parent


def read(name):
    rows = [
        json.loads(line)
        for line in (folder / (name + ".jsonl")).read_text().splitlines()
    ]
    return rows


def check(arm, rows):
    requests = [r for r in rows if "ids" in r]
    assert len(requests) > 0
    cold = requests[0]["execution"]["sample_policy"]
    print(
        arm,
        "first fused compile_us/load_us/bytes",
        cold["compile_us"],
        cold["load_us"],
        cold["cubin_bytes"],
    )
    seq = [
        (r["mode"], r["usage"]["cached_tokens"])
        for r in requests
        if r["label"] == "prefix"
    ]
    assert len(seq) == 4 and [cached > 0 for _, cached in seq] == [
        True,
        False,
        True,
        False,
    ]
    print(arm, "prefix", seq)
    for pair in ("Staged", "Dynamic"):
        for temp in ("0", "0.7"):
            trials = []
            for i in range(4):
                group = [r for r in requests if r["label"] == f"pair-{pair}-{temp}-{i}"]
                assert len(group) == 2
                a, b = group[:: 1 if i % 2 == 0 else -1]
                assert a["mode"].split("@")[0] == pair
                assert (
                    a["usage"] == b["usage"]
                    and a["ids"] == b["ids"]
                    and a["rounds"] == b["rounds"]
                )
                assert b["execution"]["sample_policy"]["reused"]
                assert all(
                    r["usage"]["cached_tokens"] == r["usage"]["prompt_tokens"]
                    for r in group
                )
                assert all(not r["execution"]["captured_variants"] for r in group)
                trials.append((a, b))

            def rate(group, key, factor):
                return (
                    factor
                    * sum(len(r["ids"]) for r in group)
                    / sum(r[key] for r in group)
                )

            for key, factor in (("elapsed_ns", 1e9), ("run_us", 1e6)):
                c, t = [rate(g, key, factor) for g in zip(*trials)]
                print(
                    arm,
                    pair,
                    temp,
                    key,
                    "control",
                    round(c, 3),
                    "fused",
                    round(t, 3),
                    "change_pct",
                    round(100 * (t / c - 1), 3),
                )
    for label in ("long", "single"):
        for path in ("host", "device"):
            g = [r for r in rows if r["label"] == label and r["name"] == path]
            assert [r["trial"] for r in g] == [0, 1, 2]
            print(
                arm,
                label,
                path,
                "first_ms",
                round(g[0]["elapsed_ns"] / 1e6, 3),
                "repeat_median_ms",
                round(median(r["elapsed_ns"] for r in g[1:]) / 1e6, 3),
            )


graph, direct = read("graph"), read("direct")
for a, b in zip(graph, direct, strict=True):
    for field in (
        "mode",
        "label",
        "ids",
        "rounds",
        "usage",
        "programs",
        "name",
        "content",
        "trial",
    ):
        assert a.get(field) == b.get(field), (a["label"], field)
print("Matched graph/direct calls", len(graph))
check("graph", graph)
check("direct", direct)

# Check the final mixed compiler + probe binary and the near-capacity control.
cg, cd = read("compose-graph"), read("compose-direct")
assert len(cg) == len(cd) == 11
for a, b in zip(cg, cd):
    for field in ("label", "mode", "ids", "rounds", "counts", "usage", "programs"):
        assert a.get(field) == b.get(field), (a["label"], field)
for panel in (cg, cd):
    for i in (0, 4):
        assert panel[i]["counts"] == panel[i + 2]["counts"]
        for k in ("ids", "rounds"):
            assert panel[i + 1][k] == panel[i + 3][k]
        assert len(panel[i + 1]["ids"]) == 64
    assert panel[-2]["ids"] == panel[-1]["ids"]
    for r in panel[-2:]:
        assert r["usage"]["prompt_tokens"] == 4092 and len(r["ids"]) == 3
print(
    "Projection histograms",
    cg[0]["counts"],
    cg[4]["counts"],
    "context tail",
    cg[-1]["usage"],
)


def activation(kind):
    prefix = "ACTIVATION_" + kind + " "
    return [
        json.loads(line[len(prefix) :])
        for line in (folder / "activations.log").read_text().splitlines()
        if line.startswith(prefix)
    ]


scores = activation("SCORE")
runs = activation("RUN")
assert len(scores) == 16 and len(runs) == 64
for arm in ("disabled", "read", "zero", "steer", "head", "expert", "layer", "restored"):
    controls = arm in ("disabled", "read", "zero", "restored")
    a, b = [r for r in scores if r["arm"] == arm]
    assert a["max_logit_delta"] == b["max_logit_delta"]
    assert controls == (a["max_logit_delta"] == 0)
    if arm != "disabled":
        assert (
            a["transition_hit"] == b["transition_hit"] == (65 if arm == "read" else 0)
        )
    warm = [
        r for r in runs if r["arm"] == arm and not r["ordinary"] and r["cached"] > 0
    ]
    assert len(warm) == 2
    if controls:
        assert all(r["first_changed"] is None for r in runs if r["arm"] == arm)
    print(
        arm,
        "max_delta",
        a["max_logit_delta"],
        "warm_speculative_ms",
        [round(r["elapsed_ns"] / 1e6, 3) for r in warm],
    )
