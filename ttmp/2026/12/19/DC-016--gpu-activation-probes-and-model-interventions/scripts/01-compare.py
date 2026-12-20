"""Check one or two perf_qwen4_cuda --study-activations logs and report observations."""
import argparse
import json
import math
import statistics
from pathlib import Path

ARMS = ("disabled", "read", "zero", "steer", "head", "expert", "layer", "restored")
CONTROLS = ("disabled", "read", "zero", "restored")
SITES = {"read": [0], "zero": [0], "steer": [0], "head": [2], "expert": [3], "layer": [1, 3, 4]}


def verify_records(row, phases):
    arm = row["arm"]
    summary = row["records"]
    if arm not in SITES:
        assert not summary and row["revision"] is None
        return
    stages = [0] if arm == "read" else [0, 1]
    records = {(r["phase"], r["site"], r["stage"]): r for r in summary}
    assert len(records) == len(summary)
    assert set(records) == {(p, s, t) for p, n in phases.items() if n
                            for s in SITES[arm] for t in stages}, (arm, phases, records.keys())
    for (phase, site, stage), r in records.items():
        assert r["revision"] == row["revision"] and r["nonfinite"] == 0
        assert r["rows"] == phases[phase]
        assert all(math.isfinite(r[k]) for k in ("sum", "squares", "maximum"))
        if arm == "expert":
            assert 0 <= r["selected"] <= r["rows"]
        else:
            assert r["selected"] == r["rows"] * (8 if site == 3 else 1)
        if stage == 1:
            before = records[phase, site, 0]
            assert r["selected"] == before["selected"] and r["finite"] == before["finite"]
            if arm == "zero":
                assert all(r[k] == before[k] for k in r if k != "stage")
            elif arm in ("head", "expert", "layer"):
                assert r["zeros"] == r["finite"] and r["maximum"] == 0


def load(path):
    scores, runs = {}, {}
    config = None
    for line in path.read_text().splitlines():
        tag, _, data = line.partition(" ")
        if tag not in ("ACTIVATION_INPUT", "ACTIVATION_SCORE", "ACTIVATION_RUN"):
            continue
        r = json.loads(data)
        if tag == "ACTIVATION_INPUT":
            assert config is None
            config = r
            continue
        assert config
        prompt = len(config["prompt"])
        key = r["arm"], r["reverse"]
        if tag == "ACTIVATION_SCORE":
            assert key not in scores
            scores[key] = r
            verify_records(r, {0: prompt})
            if r["arm"] in CONTROLS:
                assert r["max_logit_delta"] == 0
            continue
        key += r["ordinary"], r["warm"]
        assert key not in runs
        runs[key] = r
        assert len(r["ids"]) == config["limit"]
        assert r["cached"] == (prompt if r["warm"] else 0)
        verify_records(r, {0: prompt-r["cached"], 1: config["limit"]-1 if r["ordinary"] else 0,
                           2: sum(r["widths"])})
        if r["arm"] in CONTROLS:
            assert r["ids"] == runs["disabled", False, r["ordinary"], False]["ids"]
        if r["warm"]:
            assert r["ids"] == runs[key[:3] + (False,)]["ids"]
    assert len(scores) == len(ARMS)*2 and len(runs) == len(scores)*4, (len(scores), len(runs))
    print(path, "scores", len(scores), "generation trials", len(runs), "prompt IDs", len(config["prompt"]))
    for arm in ARMS:
        group = [r for r in runs.values() if r["arm"] == arm]
        times = {}
        for ordinary in (True, False):
            for warm in (False, True):
                k = ("plain" if ordinary else "dflash") + ("_warm_ms" if warm else "_cold_ms")
                times[k] = round(statistics.median(r["elapsed_ns"] for r in group
                                 if r["ordinary"] == ordinary and r["warm"] == warm) / 1e6, 3)
        print(json.dumps({"arm": arm, "logit_deltas": [scores[arm, rev]["max_logit_delta"]
                          for rev in (False, True)], "changed_outputs":sum(r["first_changed"] is not None for r in group),
                          "phase_0_selected": [r["selected"] for r in scores[arm, False]["records"]
                                               if r["stage"] == 0], **times}))
    return config, scores, runs


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("log", type=Path)
    args.add_argument("second", type=Path, nargs="?")
    opt = args.parse_args()
    config, scores, runs = load(opt.log)
    if opt.second:
        other, scores2, runs2 = load(opt.second)
        assert config == other and scores == scores2, "different score panel"
        for key, run in runs.items():
            for field in ("ids", "widths", "records"):
                assert run[field] == runs2[key][field], (key, field)
        print("Matched graph and direct scores, IDs, widths and summaries")
