"""Read a single DC-012 request capture or reduce a DC-011 benchmark panel."""

import argparse
import json
import sys
from collections import Counter, defaultdict
from itertools import zip_longest
from math import ceil
from pathlib import Path


ARMS = ("plain", "base", "native", "eight", "confidence", "groups")
PHASES = ("forward", "reverse")


def revisions(record):
    return {p["name"]: p["revision"] for p in record["programs"]}


class Capture:
    """Join one recorder's pages in receipt order. Never fill a gap by sorting."""

    def __init__(self, records):
        if not records or records[0]["kind"] != "start" or records[0]["version"] != 1:
            raise ValueError("expected a version 1 capture start")
        start = records[0]
        self.manifest = start["manifest"].copy()
        schema = self.manifest.pop("schema", None)
        if schema is None:
            schema = json.loads((Path(__file__).resolve().parents[2] /
                                "crates/inference-programs/schema.json").read_text())
        self.revisions = revisions(start)
        self.selectors = {p["revision"] for p in start["programs"]
                          if "select_verify_width" in p["hooks"]}
        self.issues = []
        self.hooks = {hook for program in start["programs"] if program["name"] == start["stats"]["name"]
                      for hook in program["hooks"]}
        self.events = defaultdict(list)
        self.rounds = []
        self.request = None
        self.output = {}
        self.replay = []
        initial = start["stats"]
        self.accounting = "pending"
        if initial["queued"]:
            self.issues.append("initial queue contains earlier records")
        if self.revisions.get(initial["name"]) != initial["revision"]:
            self.issues.append("initial recorder revision mismatch")
        previous = initial["generated"]
        lost = initial["lost"]
        count = 0
        for index, page in enumerate(records[1:], start=1):
            if page["kind"] == "end":
                if index != len(records) - 1:
                    raise ValueError("end must be the final capture record")
                self.close(initial, page, lost, count)
                break
            if page["kind"] != "page":
                raise ValueError("expected page or end")
            if (page["name"], page["revision"]) != (initial["name"], initial["revision"]):
                self.issues.append("recorder name or revision changed during drain")
            if page["lost"] < lost:
                self.issues.append("loss counter decreased")
            lost = page["lost"]
            for event in page["events"]:
                seq = event["sequence"]
                if seq != previous + 1:
                    self.issues.append(f"sequence gap expected {previous + 1}, saw {seq}")
                previous = seq
                count += 1
                if self.request is None:
                    self.request = event["request"]
                if self.request != event["request"]:
                    self.issues.append("multiple request IDs")
                hook = event["hook"]
                fields = dict(zip(schema[hook], event["values"], strict=True))
                self.events[hook].append((seq, fields))
        else:
            self.issues.append("missing capture end")
            self.accounting = f"drained={count} lost={lost - initial['lost']} final counters pending"
        self.join()

    def close(self, initial, end, lost, count):
        final = end["stats"]
        self.output = end["output"]
        if (revisions(end) != self.revisions or final["revision"] != initial["revision"]
                or final.get("name", initial["name"]) != initial["name"]):
            self.issues.append("final attachment revision changed")
        generated = final["generated"] - initial["generated"]
        dropped = final["lost"] - initial["lost"]
        queued = final["queued"]
        self.accounting = f"generated={generated} drained={count} lost={dropped} queued={queued}"
        if final["lost"] < lost or generated < 0:
            self.issues.append("final counter decreased")
        if initial["queued"] + generated != count + dropped + queued:
            self.issues.append("queue accounting mismatch")
        if dropped or queued:
            self.issues.append("lost or undrained records")
        if not self.output.get("digest") or "tokens" not in self.output:
            self.issues.append("missing output identity")

    def single(self, hook):
        entries = self.events[hook]
        if len(entries) != 1:
            self.issues.append(f"expected one {hook}, saw {len(entries)}")
            return {}
        return entries[0][1]

    def join(self):
        self.start = self.single("request_start")
        self.cache = self.single("prefill_end")
        self.service = self.single("request_end")
        if self.service and self.service["outcome"] != 1:
            self.issues.append("request did not complete successfully")
        if self.cache and self.cache["prompt"] != self.start.get("prompt"):
            self.issues.append("prefill prompt mismatch")
        delivery = [d for _,d in self.events["delivery"]]
        self.gaps = [b["elapsed_ns"] - a["elapsed_ns"] for a,b in zip(delivery,delivery[1:])]
        if "delivery" in self.hooks and not delivery and self.service.get("sent"):
            self.issues.append("missing delivery records")
        if delivery and (any(d["index"] != i for i,d in enumerate(delivery)) or
                         any(dt < 0 for dt in self.gaps) or len(delivery) != self.service.get("sent")):
            self.issues.append("delivery sequence disagrees with completion")
        samples = self.events["sample_end"]
        if any(e["index"] != i for i, (_, e) in enumerate(samples)):
            self.issues.append("noncontiguous sampling indices")
        routes = [e for _, e in self.events["expert_dispatch"]]
        if routes:
            first = routes[0]
            if any(e["layer"] != 0 or e["errors"] or e["rows"] != first["rows"]
                   or e["revision"] != first["revision"] for e in routes):
                self.issues.append("inconsistent layer zero route summary")
            if sum(e["hits"] for e in routes) != 8 * first["rows"]:
                self.issues.append("missing top-eight route hits")
        if self.cache and self.output and any(
                key in self.output and self.output[key] != self.cache[key] for key in ("cached","prompt")):
            self.issues.append("cache record disagrees with server usage")
        if self.events["request_start"] and self.events["request_end"]:
            lo = self.events["request_start"][0][0]
            hi = self.events["request_end"][0][0]
            if any(seq < lo or seq > hi for events in self.events.values() for seq, _ in events):
                self.issues.append("event outside request lifetime")
        position = self.start.get("prompt")
        last_match = None
        prior = -1
        drafts = self.events["draft_end"]
        if drafts and len(drafts) != len(self.events["round_end"]) + 1:
            self.issues.append("missing draft or round")
        hooks = ("width_decision", "verify_end", "round_end")
        for index, triple in enumerate(zip_longest(*(self.events[h] for h in hooks))):
            missing = [h for h, entry in zip(hooks, triple) if entry is None]
            if missing:
                self.issues.append("missing " + ", ".join(missing))
                break
            (i, d), (j, v), (k, r) = triple
            pos = d["position"]
            if not prior < i < j < k or not pos == v["position"] == r["position"] == position:
                self.issues.append(f"round order or position mismatch at {pos:g}")
                break
            if (index + 1 >= len(drafts) or drafts[index][1]["position"] != pos
                    or drafts[index + 1][1]["position"] != r["next_position"]
                    or not drafts[index][0] < i < j < drafts[index + 1][0] < k):
                self.issues.append(f"draft sequence mismatch at {pos:g}")
            if any(v[field] != r[field] for field in v) or d["applied"] != r["requested"]:
                self.issues.append(f"verification disagreement at {pos:g}")
            if d["revision"] and d["revision"] not in self.selectors:
                self.issues.append(f"unknown width selector revision at {pos:g}")
            if not (1 <= r["produced"] <= r["width"]
                    and r["matched"] + 1 == r["produced"] == r["retained_inputs"]
                    and r["next_position"] == pos + r["retained_inputs"]
                    and 0 <= r["callback_count"] <= min(r["remaining"], r["produced"])):
                self.issues.append(f"invalid progress at {pos:g}")
            if self.manifest["policy"] == "feedback":
                # programs/feedback.ts delegates on the first call and after any match.
                if not d["revision"]:
                    self.issues.append("feedback selector inactive")
                proposed = 4 if last_match == 0 else 0
                applied = proposed if 0 < proposed <= d["available"] else d["native"]
                if (proposed, applied) != (d["proposed"], d["applied"]):
                    self.replay.append(f"position={pos:g} expected proposal={proposed} applied={applied:g}")
            self.rounds.append((d, r))
            prior, last_match, position = k, r["matched"], r["next_position"]

    def summary(self):
        status = "INCOMPLETE " + ", ".join(dict.fromkeys(self.issues)) if self.issues else "complete"
        yield f"request={self.request} {status}"
        manifest = {k:v for k,v in self.manifest.items() if k not in ("binary_sha256","identities")}
        yield f"manifest {json.dumps(manifest, sort_keys=True)}"
        yield f"revisions {self.revisions} {self.accounting}"
        yield f"start {self.start} prefill {self.cache}"
        output = {k:v for k,v in self.output.items() if k != "gaps_ns"}
        yield f"service {self.service} output {output}"
        if self.gaps:
            p95 = sorted(self.gaps)[ceil(.95 * len(self.gaps)) - 1]
            yield f"delivery intervals={len(self.gaps)} p95_ms={p95/1e6:.3f}"
        samples = [e for _, e in self.events["sample_end"]]
        if samples:
            yield (f"sampler indices={samples[0]['index']:g}..{samples[-1]['index']:g} "
                   f"observations={len(samples)} sampled={sum(e['sampled'] for e in samples):g}")
        else:
            yield "sampler unavailable"
        routes = [e for _, e in self.events["expert_dispatch"]]
        if routes:
            yield (f"route layer=0 revision={routes[0]['revision']:g} rows={routes[0]['rows']:g} "
                   f"split={routes[0]['split_rows']:g} experts={len(routes)} "
                   f"hits={sum(e['hits'] for e in routes):g} groups={sum(e['groups'] for e in routes):g} "
                   f"errors={max(e['errors'] for e in routes):g}")
        else:
            yield "route layer=0 unavailable"
        if self.manifest["policy"] == "feedback":
            if self.issues or not self.rounds:
                yield "feedback replay unavailable"
            elif self.replay:
                yield f"feedback replay mismatch {self.replay[0]}"
            else:
                yield f"feedback replay matched {len(self.rounds)} decisions"


def timeline(records):
    """Render decoded JSONL records, including an unfinished live capture."""
    trace = Capture(records)
    lines = list(trace.summary())
    lines.append(f"draft events={len(trace.events['draft_end'])} rounds={len(trace.rounds)}")
    table = [["pos", "avail", "ema", "budget", "native", "prop", "apply", "rev", "width", "graph",
              "match", "prod", "calls", "next", "us", "ctrl_ns", "scores"]]
    for d, r in trace.rounds:
        inputs = [d[k] for k in ("position", "available", "ema", "budget", "native", "proposed", "applied", "revision")]
        result = [r[k] for k in ("width", "graph", "matched", "produced", "callback_count",
                                  "next_position", "elapsed_us", "control_ns")]
        scores = (f"confidence={d['confidence']:g} distinct={d['distinct']:g} groups={d['groups']:g}"
                  if d["features"] else "unavailable")
        table.append([f"{v:g}" for v in inputs + result] + [scores])
    widths = [max(map(len, column)) for column in zip(*table)]
    lines.extend(" ".join(value.rjust(width) for value, width in zip(row, widths)) for row in table)
    return "\n".join(lines)


def first_difference(left, right):
    for a, b in zip_longest(left.rounds, right.rounds):
        if not a or not b:
            missing = "right" if a else "left"
            return f"position={(a or b)[0]['position']:g} missing {missing} round"
        d, r = a
        other, result = b
        inputs = ["position", "available", "ema", "budget", "features"]
        if d["features"] and other["features"]:
            inputs.extend(("confidence", "distinct", "groups"))
        groups = (
            ("input", d, other, inputs),
            ("decision", d, other, ("native", "proposed", "applied")),
            ("launch", r, result, ("requested", "width", "short_ctx", "graph")),
            ("resolution", r, result, ("matched", "produced", "callback_count", "remaining",
                                        "retained_inputs", "next_position")),
        )
        for stage, x, y, fields in groups:
            for key in fields:
                if x[key] != y[key]:
                    return f"position={d['position']:g} {stage} {key} {x[key]} -> {y[key]}"
    return "none in observed rounds"


def compare(left, right):
    a, b = Capture(left), Capture(right)
    lines = ["LEFT", *a.summary(), "RIGHT", *b.summary()]
    if a.manifest["workload"] != b.manifest["workload"]:
        lines.append("comparison unavailable for different workloads")
    elif a.issues or b.issues:
        lines.append("INCOMPLETE comparison")
    else:
        same = all(a.output.get(key) == b.output.get(key) for key in ("digest", "tokens", "finish"))
        lines.append(f"same output={same} same cache={a.cache['cached'] == b.cache['cached']}")
        lines.append("first difference " + first_difference(a, b))
        for (left_decision, _), (right_decision, _) in zip(a.rounds, b.rounds):
            if left_decision["position"] != right_decision["position"]:
                break
            if left_decision["applied"] != right_decision["applied"]:
                lines.append(f"first applied width change position={left_decision['position']:g} "
                             f"{left_decision['applied']:g} -> {right_decision['applied']:g}")
                break
        else:
            if len(a.rounds) == len(b.rounds):
                lines.append("same applied widths")
    return "\n".join(lines)


def rate(rows):
    return sum(r["tokens"] for r in rows) * 1e9 / sum(r["ns"] for r in rows)


def identity(row):
    return row["sha"], row["tokens"], row["finish"]


def actions(row):
    result = Counter()
    for label, counts in row["decisions"].items():
        result[label.rsplit("/", 1)[-1]] += counts["0"]
    return result


def panel(rows):
    """Pool measured tokens and wall time. Keep each ID and phase paired across arms."""
    groups = defaultdict(dict)
    categories = {}
    for row in rows:
        q, phase, arm = row["id"], row["phase"], row["arm"]
        if arm in groups[q, phase] or row["ns"] <= 0:
            raise ValueError(f"duplicate arm or invalid duration for {q} {phase} {arm}")
        if categories.setdefault(q, row["category"]) != row["category"]:
            raise ValueError(f"category changed for {q}")
        groups[q, phase][arm] = row
    phases = {phase for _, phase in groups}
    if phases not in ({"warm", *PHASES}, {"prime-forward", "prime-reverse", *PHASES}):
        raise ValueError("expected DC-011 pilot or paired phases")
    ids = sorted(categories)
    for q in ids:
        for phase in phases:
            if set(groups[q, phase]) != set(ARMS):
                raise ValueError(f"missing or unexpected arm for {q} {phase}")
    measured = [groups[q, phase] for q in ids for phase in PHASES]
    by_arm = {a: [group[a] for group in measured] for a in ARMS}
    base = rate(by_arm["base"])
    same_cache = sum(len({r["cached"] for r in group.values()}) == 1 for group in measured)
    lines = [f"total={len(rows)} measured={len(measured)*len(ARMS)} equal_cache_pairs={same_cache}",
             "arm requests tokens seconds pooled_tokens/s delta_base_pct full_hits same_plain same_base lost"]
    for arm, rr in by_arm.items():
        hits = sum(r["cached"] == r["prompt"] for r in rr)
        lost = sum(r.get("lost", 0) for r in rr)
        same = Counter()
        for group in measured:
            for ref in ("plain", "base"):
                if identity(group[arm]) == identity(group[ref]):
                    same[ref] += 1
        lines.append(f"{arm} {len(rr)} {sum(r['tokens'] for r in rr)} {sum(r['ns'] for r in rr)/1e9:.4f} "
                     f"{rate(rr):.3f} {100*(rate(rr)/base-1):.2f} {hits} {same['plain']} {same['base']} {lost}")
    for group in measured:
        for arm, r in group.items():
            if identity(r) != identity(group["plain"]):
                lines.append(f"output mismatch vs plain {r['id']} {r['phase']} {arm}")
    for a, b in (("groups", "confidence"), ("confidence", "native")):
        different = sum(actions(g[a]) != actions(g[b]) for g in measured)
        lines.append(f"{a} vs {b} different action histograms {different}/{len(measured)}")
    lines.append("pooled_tokens/s " + " ".join(ARMS))
    for phase in PHASES:
        lines.append(phase + " " + " ".join(f"{rate([groups[q, phase][a] for q in ids]):.2f}" for a in ARMS))
    for q in ids:
        rates = [rate([groups[q, phase][a] for phase in PHASES]) for a in ARMS]
        lines.append(f"{q} {categories[q]} " + " ".join(f"{x:.2f}" for x in rates))
    return "\n".join(lines)


def load(path):
    with open(path) as stream:
        return [json.loads(line) for line in stream]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(required=True)
    for function, paths in ((timeline, ["FILE"]), (compare, ["LEFT", "RIGHT"]), (panel, ["FILE"])):
        command = commands.add_parser(function.__name__)
        command.set_defaults(run=function, paths=paths)
        for key in paths:
            command.add_argument(key)
    args = parser.parse_args()
    try:
        print(args.run(*(load(getattr(args, key)) for key in args.paths)))
    except (OSError, ValueError, KeyError, TypeError) as error:
        sys.exit(f"invalid observatory input: {error}")


if __name__ == "__main__":
    main()
