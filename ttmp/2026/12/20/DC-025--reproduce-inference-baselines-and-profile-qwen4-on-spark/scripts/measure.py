"""Reduce DC-025 data on the authoring host with the frozen DC-011 bootstrap."""
from collections import Counter, defaultdict
from pathlib import Path
from statistics import median
import json
import sys

import numpy as np

HERE = Path(__file__).resolve().parent
ARCHIVE, = HERE.parents[2].glob("19/DC-011*/scripts")
COUNT, = HERE.parents[1].glob("DC-024*/scripts")
sys.path.insert(0, str(ARCHIVE))
import estimate
import paired

DESIGN = paired.read(ARCHIVE / "schedule.json")
HISTORICAL = paired.read(ARCHIVE / "evaluate-manifest.json")
OLD = HERE / "run-65568f6"
NEW = HERE / "run-5179ac4"


def records(path):
    with path.open() as data:
        return list(map(json.loads, data))


def load(folder):
    manifest = paired.read(folder / "evaluate-manifest.json")
    if any(manifest[k] != HISTORICAL[k] for k in ("programs", "schedule")):
        raise ValueError("historical request schedule or programs changed")
    if folder != ARCHIVE:
        meta = paired.read(folder / "acquisition.json")
        expected = [w for w in HISTORICAL["weights"] if "../dense/" not in w and "dc11-" not in w]
        if (not set(expected) <= set(manifest["weights"]) or
                meta["files"]["dc11-questions.jsonl"] != paired.DIGEST or
                meta["files"]["./lunatic-local"] != manifest["binary"]):
            raise ValueError("unexpected build, question file, tokenizer or weights")
    return records(folder / "evaluations.jsonl")


def key(row):
    return tuple(row[k] for k in ("id", "phase", "family", "arm"))


def failures(before, after):
    """Record unmatched, unobservable and divergent pairs without filtering observations."""
    result = []
    for k in sorted(before.keys() | after.keys()):
        a, b = before.get(k), after.get(k)
        if (not a or not b or any(not r.get("finish") or "error" in r or
                len(r.get("ids", [])) != r.get("tokens") or not r.get("complete_ids", True)
                for r in (a, b))):
            result.append(dict(key=k, reason="missing or incomplete"))
            continue
        if a["prompt"] != b["prompt"] or any(r["cached"] != r["prompt"] for r in (a, b)):
            result.append(dict(key=k, reason="cache or prompt"))
        if a.get("prompt_hash") != b.get("prompt_hash"):
            result.append(dict(key=k, reason="input"))
        if diff := estimate.first_difference(a, b):
            result.append(dict(key=k, reason="output", **diff))
    return result


def rates(rows):
    result = dict(n=len(rows), tokens=sum(r["tokens"] for r in rows),
                  finishes=dict(Counter(r["finish"] for r in rows)))
    steps = [s for r in rows for s in r["rounds"]]
    result.update(estimate.family_summary(rows))
    result["rounds"] = len(steps)
    if steps and isinstance(steps[0], dict):
        result["verified_positions"] = int(sum(s["width"] for s in steps))
        result["matched"] = int(sum(s["matched"] for s in steps))
    elif steps:
        result["verified_positions"] = sum(s[1] for s in steps)
        result["matched"] = sum(s[2] for s in steps)
    result["worker"] = 1e6 * result["tokens"] / sum(r["service_us"] for r in rows)
    gaps = [y - x for r in rows for x, y in zip(r["send_ns"], r["send_ns"][1:])]
    if gaps:
        result["post_first"] = 1e9 * len(gaps) / sum(gaps)
    return result


def compare(left, right):
    errors = failures(left, right)
    out = dict(failures=errors)
    # Every available completion stays in the descriptive rates. Publish a
    # fixed-output interval only for complete pairs with matching prefixes.
    for name, group in [("before", left), ("after", right)]:
        full = [r for r in group.values() if r.get("finish") and "error" not in r]
        if full:
            out[name] = rates(full)
    if errors:
        return out
    def shape(r):
        return [(s["position"], s["requested"], s["width"], s["matched"], s["callback_count"])
                if isinstance(s, dict) else tuple(s) for s in r["rounds"]]
    out["different_plan_keys"] = [k for k in left if shape(left[k]) != shape(right[k])]
    out["different_plans"] = len(out["different_plan_keys"])
    families = sorted({r["id"] for r in left.values()})
    rng = np.random.default_rng(DESIGN["request"]["seed"])
    draws = rng.integers(0, len(families), (estimate.BOOTSTRAPS, len(families)))
    sums = []
    detail = out["families"] = {}
    for qid in families:
        pair = [[r for r in data.values() if r["id"] == qid] for data in (left, right)]
        label = pair[0][0]["family"]
        detail[label] = [rates(g)["http"] for g in pair]
        sums.append([sum(r["elapsed_ns"] for r in g) for g in pair])
    # With fixed outputs the rate ratio reduces to inverse pooled duration.
    total = np.array(sums)
    samples = np.vstack([total.sum(axis=0), total[draws].sum(axis=1)])
    out["http_gain_pct"] = estimate.percent_change(samples[:, 0], samples[:, 1])
    return out


def group(rows):
    groups = defaultdict(dict)
    for r in rows:
        k = key(r)[:3]
        arm = groups[r["arm"]]
        if k in arm:
            raise ValueError(f"duplicate trial {key(r)}")
        arm[k] = r
    return groups


def historical():
    panels = {}
    details = {}
    for name, folder in (("archive", ARCHIVE), ("old", OLD), ("new", NEW)):
        rows = load(folder)
        issues = []
        for r in rows:
            if "error" in r or not r.get("finish"):
                issues.append([key(r), "incomplete"])
                continue
            estimate.check_invocations(r)
            if any(r[k] != r["prime"][k] for k in ("digest", "tokens", "finish", "prompt")):
                issues.append([key(r), "prime disagreement"])
        g = panels[name] = group(rows)
        details[name] = dict(rows=len(rows), issues=issues,
                             schedule=[key(r) for r in rows] == list(paired.schedule(DESIGN, "evaluate")),
                             policy={arm: compare(g["no-route" if arm in ("route", "shuffled") else "base"],
                                                  g[arm]) for arm in DESIGN["arms"]})
    for name, a, b in [("rebuild", "archive", "old"), ("revision", "old", "new")]:
        details[name] = {arm: compare(panels[a][arm], panels[b][arm]) for arm in DESIGN["arms"]}
    return details


def mixed():
    manifest, *rows = records(HERE / "typed/mixed.jsonl")
    if manifest["fixture"] != paired.digest(COUNT / "05-live.json"):
        raise ValueError("typed programs changed")
    rows_clean = []
    warnings = []
    for prime, r in zip(rows[::2], rows[1::2], strict=True):
        if not prime["prime"] or r["prime"] or key(prime) != key(r):
            raise ValueError("unpaired prime")
        if prime["tokens"] != r["tokens"] or not prime["complete_ids"]:
            warnings.append(key(r))
        u = r["usage"]
        rows_clean.append(dict(r, ids=r["tokens"], tokens=u["completion_tokens"],
                               prompt=u["prompt_tokens"], cached=u["cached_tokens"],
                               elapsed_ns=1000*r["elapsed_us"], service_us=r["run_us"], send_ns=[]))
    g = group(rows_clean)
    return dict(warnings=warnings, requests=len(rows_clean),
                recaptures=sum(bool(r["execution"]["captured_variants"]) for r in rows_clean),
                policy={arm: compare(g["Program"], g[arm]) for arm in g})


def counting():
    result = {}
    for name in ("graph", "direct"):
        file = name + ".jsonl"
        rows = records(HERE / "counting" / file)
        ref = records(COUNT / file)
        diffs = []
        for a, b in zip(ref, rows, strict=True):
            for k in ("label", "mode", "programs", "tokens", "finish", "usage", "rounds"):
                if a.get(k) != b.get(k):
                    diffs.append([b["label"], b["mode"], k])
        pairs = {}
        for variant in ("Greedy", "Identity", "Scaled", "Half"):
            matches = [r for r in rows if r["label"].startswith("pair-" + variant + "-")]
            arms = [[r for r in matches if r["mode"].split("@")[0] == p] for p in ("Program", variant)]
            def summary(panel):
                return dict(http=median(1e6 * len(r["tokens"]) / r["elapsed_us"] for r in panel),
                            worker=1e6*sum(len(r["tokens"]) for r in panel)/sum(r["run_us"] for r in panel),
                            hits=sum(s[2] for r in panel for s in r["rounds"]),
                            proposed=sum(s[1]-1 for r in panel for s in r["rounds"]))
            pairs[variant] = dict(rates=list(map(summary, arms)),
                                  divergent=sum(a["tokens"] != b["tokens"] for a,b in zip(*arms, strict=True)))
        result[name] = dict(archive_differences=diffs, pairs=pairs)
    return result


def profile(folder):
    # Host timestamps delimit contiguous phases. Device events are a second,
    # overlapping clock, so report them separately.
    clocks = ["prepare", "submit", "submitted", "synchronized", "callbacks", "resolved"]
    result = {}
    for file in ("graphs.txt", "direct.txt"):
        rows = [json.loads(line[5:]) for line in (folder / file).read_text().splitlines()
                if line.startswith("GAPS ")]
        data = [t for r in rows if r["phase"] in ("forward", "reverse") and r["timing"]
                for t in r["timing"]]
        host = {a + "_to_" + b: sum(t[b+"_ns"] - t[a+"_ns"] for t in data)/1e6
                for a, b in zip(clocks, clocks[1:])}
        device = {name: sum(t[name+"_us"] for t in data)/1e3 for name in ("before_gpu", "gpu")}
        result[file] = dict(marked_rounds=len(data), host_ms=host, stream_ms=device)
    return result


def relay():
    live, *rows = records(HERE / "typed/relay.jsonl")
    replay, *repeated = records(HERE / "typed/replay.jsonl")
    if live != replay:
        raise ValueError("Relay deployment changed")
    result = []
    for turn in (0, 1):
        selected = [r for r in rows if r["turn"] == turn]
        metrics, = [r for r in selected if r["kind"] == "turn"]
        requests = [r for r in selected if r["kind"] == "call"]
        calls = []
        for a, b in zip(requests, [r for r in repeated if r["turn"] == turn], strict=True):
            if a["index"] != b["index"]:
                raise ValueError("unmatched replay")
            complete = a["complete"]
            exact = a["complete_ids"] and b["complete_ids"]
            fields = ("name", "arguments")
            def args(tools):
                return [[t[f] for f in fields] for t in tools]
            calls.append(dict(usage=complete["usage"], finish=complete["finish_reason"],
                              queue_us=complete["queue_us"], run_us=complete["run_us"],
                              first_text_us=a.get("first_text_us"), first_code_us=a.get("first_code_us"),
                              final_call_us=a["tools"][-1]["at"] if a["tools"] else None,
                              tool_fragments=len(a["deltas"]), complete_us=a["end_us"],
                              replay_elapsed_us=b["elapsed_us"], replay_first_code_us=b["first_code_us"],
                              same_ids=(a["ids"] == b["tokens"]) if exact else None,
                              same_calls=args(a["tools"]) == args(b["calls"]),
                              same_usage=complete["usage"] == b["usage"],
                              same_finish=complete["finish_reason"] == b["finish"]))
        receipts = [[r["name"], r["state"], r["at"]] for r in selected if r["kind"]=="receipt"]
        result.append(dict(turn=turn, wall_us=metrics["elapsed_us"], receipts=receipts,
                           tokens=sum(c["usage"]["completion_tokens"] for c in calls), calls=calls))
    return result


if __name__ == "__main__":
    print(json.dumps(dict(heldout=historical(), mixed=mixed(), counting=counting(),
                          profile=profile(HERE / "gaps"), relay=relay()), indent=2, allow_nan=False))
