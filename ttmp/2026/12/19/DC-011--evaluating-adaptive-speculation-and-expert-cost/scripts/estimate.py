"""Fit only on tuning families. Join diagnostics and reduce frozen HTTP trials locally with NumPy."""
from collections import Counter, defaultdict
from math import ceil
import json
import numpy as np
from paired import adaptive, digest, read, schedule, write


def trials(folder, stage, design):
    name = "probes.jsonl" if stage == "probe" else "evaluations.jsonl"
    manifest = read(folder / (stage + "-manifest.json"))
    if manifest["schedule"] != digest(folder / "schedule.json"):
        raise ValueError("run manifest has the wrong schedule")
    expected = schedule(design, stage)
    with (folder / name).open() as f:
        for key, row in zip(expected, map(json.loads, f), strict=True):
            if key != tuple(row[k] for k in ("id", "phase", "family", "arm")) or "error" in row:
                raise ValueError(f"incomplete scheduled trial at {key}")
            yield row


def check_invocations(row):
    """A valid attachment digest alone cannot show that its hook ran."""
    n = len(row["rounds"])
    stats = row["stats"]
    arm = row["arm"]
    expected = 1 + 2 * len(row["ids"]) + n
    if stats["record"]["generated"] != expected or stats["record"]["calls"] != expected:
        raise ValueError("recorder counts disagree with deliveries and rounds")
    if arm == "base":
        if "policy" in stats:
            raise ValueError("unexpected selector in baseline")
        return
    calls = 1 if arm == "plain" else n
    if arm.startswith("probe") or arm in ("route", "no-route", "shuffled"):
        calls *= 2
    events = calls if arm.startswith("probe") or arm == "emit" else 0
    if (stats["policy"]["calls"], stats["policy"]["generated"]) != (calls, events):
        raise ValueError(f"inactive or unexpected program calls at {row['id']} / {arm}")


def matched(rows, split):
    """Same prompt, position, preceding committed IDs and width menu.

    The two histories can have different previous costs and acceptance EMAs.
    Retain both observed pre-decision views, sharing the paired outcome.
    """
    requests = defaultdict(dict)
    for row in rows:
        if row["phase"] == split:
            requests[row["id"]][row["arm"]] = row
    pairs = []
    audit = Counter()
    for qid, group in requests.items():
        a, b = group["probe4"], group["probe8"]
        if any(t["prompt"] != t["cached"] for t in (a, b)) or a["prompt"] != b["prompt"]:
            raise ValueError(f"unequal priming at {qid}")
        if identity(a) != identity(b):
            audit["different_requests"] += 1
        for probe in (a, b):
            previous = (0, 0, 0)
            for r in probe["rounds"]:
                if (r["last_width"], r["last_distinct"], r["last_groups"]) != previous:
                    raise ValueError(f"selector used the wrong preceding launch at {qid}")
                if (r["groups4"] != r["distinct4"] or r["groups8"] != r["distinct8"]
                        or r["distinct8"] < r["distinct4"]):
                    raise ValueError("distinct and group counts inconsistent with top-eight uniqueness")
                previous = min(r["width"], 8), r["distinct8"], r["groups8"]
                audit["verified_history"] += 1
        wide = {r["position"]: r for r in b["rounds"]}
        audit["four_rounds"] += len(a["rounds"])
        audit["eight_rounds"] += len(b["rounds"])
        for narrow in a["rounds"]:
            other = wide.get(narrow["position"])
            if other is None:
                continue
            audit["coincident"] += 1
            if (narrow["width"], other["width"], narrow["available"], other["available"]) != (4, 8, 8, 8):
                audit["other_shape"] += 1
                continue
            committed = int(narrow["position"] - a["prompt"]) + 1
            if committed < 1 or a["ids"][:committed] != b["ids"][:committed]:
                audit["different_prefix"] += 1
                continue
            if narrow["confidence"] != other["confidence"]:
                audit["different_confidence"] += 1
            if narrow["distinct4"] != other["distinct4"]:
                audit["different_footprint"] += 1
            audit["paired"] += 1
            # The terminal EOS callback may consume a target row without sending a token.
            outcome = dict(y4=min(narrow["callback_count"], len(a["ids"]) - committed),
                           y8=min(other["callback_count"], len(b["ids"]) - committed),
                           t4=narrow["elapsed_us"], t8=other["elapsed_us"])
            if min(outcome["y4"], outcome["y8"]) < 0 or min(outcome["t4"], outcome["t8"]) <= 0:
                raise ValueError(f"invalid publication or timing at {qid}")
            for r in (narrow, other):
                pairs.append(dict(id=qid, **outcome, position=r["position"], ema=r["ema"],
                                  confidence=r["confidence"], p_min=r["p_min"],
                                  last_width=min(8, r["last_width"]), last_distinct=r["last_distinct"],
                                  absolute=other["distinct8"], marginal=other["distinct8"] - other["distinct4"]))
    if not pairs:
        raise ValueError("no matching prefixes for " + split)
    audit["paired_questions"] = len({row["id"] for row in pairs})
    audit["views_with_history"] = sum(bool(row["last_width"]) for row in pairs)
    return pairs, dict(audit)


def identity(row):
    return row["ids"], row["digest"], row["finish"], row["tokens"]


BASE = ["confidence", "ema", "position", "last_width"]


def permute(rows):
    # Reassign training features only. Preserve the preceding shape and context
    # chunk (512 is the server's prefill chunk). Live inference has no donor lookup.
    cells = defaultdict(list)
    for i, row in enumerate(rows):
        cells[row["last_width"], row["position"] // 512].append(i)
    out = [dict(row) for row in rows]
    rng = np.random.default_rng(42)
    for ids in cells.values():
        for i, j in zip(ids, rng.permutation(ids)):
            out[i]["last_distinct"] = rows[j]["last_distinct"]
    return out


def regress(rows, extra):
    # Estimate incremental outputs and incremental time. Convert time to outputs
    # at the measured four-row tuning rate. All arms share the same conversion.
    fields = BASE + extra
    x = np.array([[1] + [r[k] for k in fields] for r in rows])
    y = np.array([[r["y8"] - r["y4"], r["t8"] - r["t4"]] for r in rows])
    rate = sum(r["y4"] for r in rows) / sum(r["t4"] for r in rows)
    beta, _, rank, _ = np.linalg.lstsq(x, y, rcond=None)
    # Program constants use f32. Compare the same rounded values in offline replay.
    weights = np.asarray(beta[:, 0] - rate * beta[:, 1], dtype=np.float32)
    return dict(fields=fields, weights=weights.tolist(), rank=int(rank), rate=rate,
                delta_outputs=beta[:, 0].tolist(), delta_us=beta[:, 1].tolist())


def choose(model, row):
    w = model["weights"]
    return w[0] + sum(v * row[k] for v, k in zip(w[1:], model["fields"])) > 0


def policy(model):
    w = model["weights"]
    expr = str(w[0])
    for beta, field in zip(w[1:], model["fields"]):
        name = "previous" if field == "last_width" else "r." + field
        expr += (" + " if beta >= 0 else " - ") + str(abs(beta)) + " * " + name
    # Track the previous shape without requesting expert telemetry in the baseline.
    return ('const previous = state("width")\n'
            'on("round_end", r => { if (r.width > 8) previous = 8; else previous = r.width })\n'
            + adaptive(expr + " <= 0"))


def selected_rate(rows, decisions):
    values = [(r["y8"], r["t8"]) if d else (r["y4"], r["t4"]) for r, d in zip(rows, decisions, strict=True)]
    return 1e6 * sum(v[0] for v in values) / sum(v[1] for v in values)


def fit(folder):
    design = read(folder / "schedule.json")
    rows, audit = matched(trials(folder, "probe", design), "tune")
    # Candidate thresholds are exactly the distinct observed minima plus
    # the endpoint that declines all prefixes with confidence below one.
    thresholds = sorted({float(np.float32(r["p_min"])) for r in rows} | {0., 1.})
    threshold = max(thresholds, key=lambda v: selected_rate(rows, [r["p_min"] >= v for r in rows]))
    shuffled = permute(rows)
    audit["training_views_reassigned"] = sum(x["last_distinct"] != y["last_distinct"] for x,y in zip(rows, shuffled))
    models = {"no-route": regress(rows, []), "route": regress(rows, ["last_distinct"]),
              "shuffled": regress(shuffled, ["last_distinct"]),
              "absolute-oracle": regress(rows, ["absolute"]), "marginal-oracle": regress(rows, ["marginal"])}
    write(folder / "fit.json", dict(tuning=audit, threshold=threshold, models=models,
                                     probes_sha256=digest(folder / "probes.jsonl")))
    print("training", audit, "lookahead threshold", threshold)
    return {**{name: policy(models[name]) for name in ("no-route", "route", "shuffled")},
            "lookahead": adaptive(f"r.p_min < {threshold}")}


def diagnostics(rows, fit):
    test, audit = matched(rows, "test")
    marginal = [r["marginal"] for r in test]
    audit["marginal_distinct"] = dict(min=min(marginal), mean=sum(marginal)/len(marginal), max=max(marginal))
    policies = {k: [choose(m, r) for r in test] for k,m in fit["models"].items()}
    policies.update({"four": [False] * len(test), "eight": [True] * len(test),
                     "lookahead": [r["p_min"] >= fit["threshold"] for r in test]})
    return dict(audit=audit, choices={k: dict(tokens_s=selected_rate(test, p), picks8=sum(p),
                changed_from_no_route=sum(a != b for a,b in zip(p, policies["no-route"])))
                for k,p in policies.items()})


# Estimation protocol frozen in schedule.json before the probe.
TAIL = 0.025
# Binomial Monte Carlo standard deviation <= 1/10 of either 2.5% tail.
BOOTSTRAPS = ceil(TAIL * (1 - TAIL) / (TAIL / 10) ** 2)


def comparisons(families, arms, rng):
    """One row per family with all passes kept together. Same draw matrix in every arm."""
    count = len(families)
    sample_ids = rng.integers(0, count, (BOOTSTRAPS, count))
    weights = np.stack([np.bincount(idx, minlength=count) for idx in sample_ids])
    weights = np.vstack([np.ones(count, dtype=int), weights])
    result = {}
    for arm in arms:
        grouped = [family[arm] for family in families.values()]
        all_rows = [r for g in grouped for r in g]
        def total(f):
            return weights @ np.array([sum(f(r) for r in g) for g in grouped], dtype=np.float64)

        def p95(extract):
            # Weighted nearest rank over actual gaps. Keep the order inside
            # each request when deriving gaps, never across request boundaries.
            indexed = sorted((dt, i) for i,g in enumerate(grouped) for r in g for dt in extract(r))
            if not indexed:
                return np.full(len(weights), np.nan)
            values, family = map(np.array, zip(*indexed))
            def quantile(w):
                cumulative = np.cumsum(w[family])
                if not cumulative[-1]:
                    return np.nan
                return values[np.searchsorted(cumulative, ceil(.95 * cumulative[-1]))] / 1e6
            return np.array([quantile(w) for w in weights])

        times = total(lambda r:r["elapsed_ns"])
        sent = total(lambda r:len(r["ids"]))
        raw = total(lambda r:r["tokens"])
        gaps = lambda r: [b - a for a,b in zip(r["send_ns"], r["send_ns"][1:])]
        if any(d < 0 for r in all_rows for d in gaps(r)):
            raise ValueError("nonmonotonic callback clock")
        # Post-prefill clock starts at first send, ends at last send, and excludes
        # the first token and all later HTTP teardown. Include handoff gaps.
        between = total(lambda r:sum(gaps(r)))
        decoded = total(lambda r:max(0, len(r["ids"]) - 1))
        signatures = Counter(int(step["width"]) for r in all_rows for step in r["rounds"])
        result[arm] = dict(
            service=sent * 1e6 / total(lambda r:r["service_us"]),
            http=raw * 1e9 / times,
            decode=np.divide(decoded * 1e9, between, out=np.full(len(weights), np.nan), where=between > 0),
            time=times,
            tail=p95(gaps),
            client=p95(lambda r:r["gaps_ns"]),
            record=dict(requests=len(all_rows), server_sends=int(sent[0]), usage_tokens=int(raw[0]),
                        rounds=sum(signatures.values()), widths=dict(signatures),
                        emitted_program_events=sum(r["stats"].get("policy", {}).get("generated", 0) for r in all_rows),
                        policy_ns=int(total(lambda r:r["stats"].get("policy",{}).get("execution_ns",0))[0]),
                        control_ns=int(total(lambda r:sum(s["control_ns"] for s in r["rounds"]))[0]),
                        first_content_ns=[r["first_content_ns"] for r in all_rows],
                        finishes=dict(Counter(r["finish"] for r in all_rows))))
    return result


def percent_change(a, b):
    if np.any(~np.isfinite(a)) or np.any(~np.isfinite(b)) or np.any(b <= 0):
        return None
    v = 100 * (a / b - 1)
    return [float(v[0]), *np.quantile(v[1:], [TAIL, 1 - TAIL]).tolist()]


def first_difference(a, b):
    if identity(a) == identity(b):
        return None
    i = next((i for i, pair in enumerate(zip(a["ids"], b["ids"])) if pair[0] != pair[1]),
             min(len(a["ids"]), len(b["ids"])))
    return dict(index=i if a["ids"] != b["ids"] else None,
                expected=a["ids"][i:i+1], actual=b["ids"][i:i+1],
                expected_finish=a["finish"], actual_finish=b["finish"])


def family_summary(rows):
    ordered = sorted(dt for row in rows for dt in np.diff(row["send_ns"]).tolist())
    return dict(http=1e9 * sum(r["tokens"] for r in rows) / sum(r["elapsed_ns"] for r in rows),
                callback_ms=ordered[ceil(.95 * len(ordered)) - 1] / 1e6 if ordered else None)


def reduce(rows, design):
    groups, warnings = defaultdict(dict), []
    for row in rows:
        group = groups[row["id"], row["phase"]]
        group[row["arm"]] = row
        if (row["prompt"] != row["cached"] or
                any(row[k] != row["prime"][k] for k in ("digest", "tokens", "finish", "prompt"))):
            warnings.append([row["id"], row["phase"], row["arm"]])
    families = defaultdict(lambda:defaultdict(list))
    differences = []
    mismatched_widths, versus_reference = Counter(), Counter()
    for (qid, phase), group in groups.items():
        for arm, row in group.items():
            families[qid][arm].append(row)
            diff = first_difference(group["plain"], row)
            if diff:
                differences.append(dict(id=qid, phase=phase, arm=arm, **diff))
            shape = lambda r:[(s["position"],s["requested"],s["width"]) for s in r["rounds"]]
            if shape(row) != shape(group["base"]):
                mismatched_widths[arm] += 1
            ref = "no-route" if arm in ("route", "shuffled") else "base"
            if shape(row) != shape(group[ref]):
                versus_reference[arm] += 1

    values = comparisons(families, design["arms"], np.random.default_rng(design["request"]["seed"]))
    result = {}
    for arm, m in values.items():
        ref = "no-route" if arm in ("route", "shuffled") else "base"
        result[arm] = dict(**m["record"], reference=ref, different_widths=mismatched_widths[arm],
                           different_from_ref=versus_reference[arm],
                           mismatch=sum(row["arm"] == arm for row in differences),
                           by_id={qid:family_summary(family[arm]) for qid, family in families.items()},
                           measurements={key:float(m[key][0]) if np.isfinite(m[key][0]) else None
                                         for key in ("service", "http", "decode", "tail", "client")},
                           relative={key:percent_change(m[key], values[ref][key])
                                     for key in ("service", "http", "decode", "time", "tail")})
    return dict(families=len(families), bootstraps=BOOTSTRAPS, warnings=warnings,
                divergences=differences, arms=result, qualification=design["qualification"])


def report(folder):
    design, model = read(folder / "schedule.json"), read(folder / "fit.json")
    if model["probes_sha256"] != digest(folder / "probes.jsonl"):
        raise ValueError("training source changed")
    first, second = (read(folder / (stage + "-manifest.json")) for stage in ("probe", "evaluate"))
    if any(first[k] != second[k] for k in ("binary", "weights", "schedule")):
        raise ValueError("model, binary or configuration changed between phases")
    for stage, manifest in (("fixed", first), ("fit", second)):
        for name, info in read(folder / (stage + "-programs.json")).items():
            if manifest["programs"][name] != info["sha256"] or second["programs"][name] != info["sha256"]:
                raise ValueError("program changed between phases")
    panel, probes = (list(trials(folder, stage, design)) for stage in ("evaluate", "probe"))
    for row in panel + probes:
        check_invocations(row)
    data = reduce(panel, design)
    data["offline"] = diagnostics(probes, model)
    print(json.dumps(data, indent=2, allow_nan=False))
