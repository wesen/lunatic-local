"""DC-020 switching study. Use an isolated, authenticated, single-slot Spark server.

Prepare compiled handlers locally. On the Spark put programs.json and the DC-018
infer.py beside this file. Neither the bearer token nor the headers are archived.
"""
import argparse
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
from statistics import mean, median
import subprocess
from threading import Barrier
from time import perf_counter_ns

HERE = Path(__file__).resolve().parent
PROMPTS = [
    "Write a Python function for a stable priority queue and provide tests.",
    "Implement a deque in Python using a linked list. Include unit tests.",
    "Write a Python function for iterative mergesort and provide tests.",
]
# The first two are the A/B controls. C and D share a graph implementation,
# but each binds a different before_route program and must recompute the prompt.
MODES = {
    "A": ["four"],
    "B": ["four", "expert-count"],
    "C": ["four", "zero"],
    "D": ["four", "router"],
    "Host": ["four", "requests"],
    "Read0": ["four", "probe0"],
    "Read1": ["four", "probe1"],
    "Alias0": ["four", "alias0"],
    "Plain": ["plain"],
    "PlainCount": ["plain", "expert-count"],
}
CONFIG = {"A": "base", "Host": "base", "B": "count", "C": "bias", "D": "bias",
          "Read0": "read0", "Read1": "read1", "Alias0": "read0",
          "Plain": "base", "PlainCount": "count"}
# 32 is the fixed output budget in the worked example. Even with one-token
# progress, delivery and round records fit the program's 256-event queue.
LIMIT = 32
PANELS = {"fixed-a": ("A", "A"), "fixed-b": ("B", "B"), "alternating": ("A", "B"),
          "compatible": ("A", "Host"), "concurrent-a": ("A", "A"),
          "concurrent-b": ("B", "B"), "concurrent-mixed": ("A", "B"),
          "concurrent-compatible": ("A", "Host")}


def prepare():
    tools = HERE.parents[5] / "tools/decoding-compiler"

    def compile_file(path):
        return json.loads(subprocess.check_output(["node", tools / "programs.mjs", path]))

    programs = []
    for name in ("four", "expert-count", "zero", "router", "requests", "plain"):
        entry = {"name": name, "artifact": compile_file(tools / "programs" / (name + ".ts"))}
        if name == "expert-count":
            entry["results"] = ["hits", "errors", "groups"]
            entry["result_types"] = dict.fromkeys(entry["results"], "counter")
        programs.append(entry)
    programs.append({"name": "audit", "artifact": compile_file(HERE / "audit.ts")})
    print("[\n" + ",\n".join(json.dumps(p, separators=(",", ":")) for p in programs) + "\n]")


def document(programs, model):
    fields = ["layer", "phase", "rows", "selected", "nonfinite", "squares", "revision"]
    for name, layer in (("probe0", 0), ("probe1", 1), ("alias0", 0)):
        # The activation operator descriptor is resolved against the loaded target.
        code = [{"line": 1, "op": {"field": [i, key]}} for i, key in enumerate(fields)]
        code.append({"line": 2, "op": {"emit": list(range(len(fields)))}})
        spec = {"model": model, "layer": layer, "operation": {"probe": "mlp_input"}}
        programs.append({"name": name, "artifact": {
            "version": 1, "hook": "activation_summary", "activation": spec, "code": code}})
    return {"programs": programs, "modes": [
        {"name": k, "programs": v + ["audit"]} for k, v in MODES.items()]}


def schedule():
    # Displace any startup captures. Warm first with a different input so the
    # first A has an unambiguous cold prefill even when the server is reused.
    yield "seed", False, [("Read0", 1, True), ("Read1", 1, True)]
    yield "control", False, [(name, 0, False) for name in ("A", "B", "A", "C", "D", "D", "B")]
    yield "probes", False, [(name, 0, False) for name in ("Read0", "Read1", "Alias0", "Read0")]
    yield "ordinary", False, [(name, 0, False) for name in ("Plain", "PlainCount", "Plain")]
    yield "prime", False, [("A", 0, True), ("B", 0, True)]
    # Two passes counterbalance which client submits the first member and
    # which order the panels occur in. A warmup separates all cold pairs.
    for direction in ("forward", "reverse"):
        names = list(PANELS)
        if direction == "reverse":
            names.reverse()
        for cache in ("warm", "cold"):
            for name in names:
                key = "/".join((direction, cache, name))
                yield "prime/" + key, False, [("A", 0, True)]
                jobs = list(zip(PANELS[name], (1, 2) if cache == "cold" else (0, 0), (False, False)))
                if direction == "reverse":
                    jobs.reverse()
                yield key, name.startswith("concurrent"), jobs


def run(args):
    from infer import Client

    model = args.model.resolve(strict=True)
    programs = json.loads((HERE / "programs.json").read_text())
    pins = Client(args.url, args.token).install(document(programs, str(model)))

    def request(job, gate):
        name, prompt, warmup = job
        client = Client(args.url, args.token)
        method = client.warmup if warmup else client.infer
        params = dict(mode=pins[name], messages=[{"role": "user", "content": PROMPTS[prompt]}],
                      max_tokens=LIMIT, temperature=0)
        events, results, text = [], [], []
        first = terminal = None
        if gate is not None:
            gate.wait()
        start = perf_counter_ns()
        for event in method(**params):
            kind = event["type"]
            if kind == "text.delta" and event["text"]:
                first = first or perf_counter_ns()
                text.append(event["text"])
            elif kind == "program.event":
                events.append([event["program"], event["channel"], event["value"]])
            elif kind == "program.result":
                results.append(event)
            elif kind == "inference.complete":
                terminal = event
                end = perf_counter_ns()
        if terminal is None:
            raise ValueError(f"{name} incomplete stream")
        return dict(name=name, mode=pins[name], prompt=prompt, warmup=warmup, start_ns=start,
                    end_ns=end, first_ns=first, digest=hashlib.sha256("".join(text).encode()).hexdigest(),
                    events=events, results=results, terminal=terminal)

    with ThreadPoolExecutor(max_workers=2) as pool:
        for panel, concurrent, jobs in schedule():
            if concurrent:
                gate = Barrier(len(jobs))
                tasks = [pool.submit(request, job, gate) for job in jobs]
                rows = [task.result() for task in tasks]
            else:
                rows = [request(job, None) for job in jobs]
            for row in rows:
                print(json.dumps(dict(panel=panel, **row), separators=(",", ":")), flush=True)


def outputs(row):
    """Use real delivery IDs and rounds. Text chunk boundaries are arbitrary."""
    tokens, widths, probes = [], [], []
    for program, channel, value in row["events"]:
        if program == "audit" and channel == "delivery_id":
            index, token = value
            assert index == len(tokens), (row["panel"], value)
            tokens.append(int(token))
        elif program == "audit" and channel == "round_end":
            width, graph = value
            widths.append((int(width), bool(graph)))
        elif channel == "activation_summary":
            layer, phase, count, selected, bad, squares, revision = value
            assert count == selected and bad == 0 and squares >= 0
            probes.append((program, int(layer), int(phase), int(count), squares, int(revision)))
    return tokens, widths, probes


def validate(row):
    name = row["name"]
    end = row["terminal"]
    usage, stats = end["usage"], end["execution"]
    assert row["mode"] == f'{name}@{end["mode_revision"]}', (row["mode"], end)
    assert end["queue_us"] >= 0 and end["run_us"] > 0
    assert stats["cached_tokens"] == usage["cached_tokens"]
    assert 0 <= stats["free_bytes"] <= stats["total_bytes"]
    assert 0 < stats["resident_configs"] <= 2 and 0 <= stats["resident_graphs"] <= 100
    assert stats["resident_graphs"] == stats["captures"] - stats["retired_graphs"]
    results = {e["program"]: e for e in row["results"]}
    assert len(results) == len(row["results"])
    assert set(results) == set(MODES[name] + ["audit"]), (name, results.keys())
    assert all(not r["lost"] and not r["dropped"] for r in results.values())
    tokens, widths, probes = outputs(row)
    assert len(tokens) == usage["completion_tokens"] == LIMIT, (name, len(tokens), usage)
    assert row["first_ns"] is not None and row["start_ns"] <= row["first_ns"] <= row["end_ns"]
    assert bool(widths) == ("four" in MODES[name])
    assert all(w == 4 for w, _ in widths), widths
    rows = usage["prompt_tokens"] - usage["cached_tokens"]
    if "expert-count" in results:
        counts = results["expert-count"]["value"]
        assert counts["hits"] > 0 and counts["errors"] == 0, counts
    if name in ("Read0", "Alias0", "Read1"):
        handler = MODES[name][1]
        layer = 1 if name == "Read1" else 0
        expected = {2: sum(w for w, _ in widths)}
        if rows:
            expected[0] = rows
        assert {p: n for _, _, p, n, _, _ in probes} == expected, (name, probes, expected)
        assert len(probes) == len(expected)
        assert all(program == handler and observed == layer and revision == results[handler]["revision"]
                   for program, observed, _, _, _, revision in probes), probes
    else:
        assert not probes
    return tokens, widths, probes


def check(path):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    expected = [(panel, *job) for panel, _, jobs in schedule() for job in jobs]
    assert [(r["panel"], r["name"], r["prompt"], r["warmup"]) for r in rows] == expected
    by_panel = defaultdict(list)
    for r in rows:
        by_panel[r["panel"]].append(r)
    ordered = sorted(rows, key=lambda r: r["terminal"]["sequence"])
    assert [r["panel"] for r in ordered] == [r["panel"] for r in rows]
    assert len({r["terminal"]["id"] for r in rows}) == len(rows)
    graph = bool(outputs(rows[0])[1][0][1])
    prev = previous = None
    seen, include, controls = set(), {}, []
    totals, recaptures = Counter(), 0
    counters = ("requests", "switches", "captures", "replays", "direct", "evictions", "retired_graphs")
    memory = []
    for row in ordered:
        name = row["name"]
        panel = row["panel"]
        end = row["terminal"]
        stats = end["execution"]
        memory.append(stats["free_bytes"])
        usage = end["usage"]
        tokens, widths, probes = validate(row)
        assert all(g == graph for _, g in widths)
        # C uses a neutral bias. D can change the target. Ordinary one-row
        # generation is evaluated against its own direct reference too.
        mode = "D" if name == "D" else ("plain" if "plain" in MODES[name] else "four")
        answer = (tokens, row["digest"])
        key = (row["prompt"], mode)
        assert include.setdefault(key, answer) == answer, (panel, key)
        fingerprint = (tokens, row["digest"], [w for w, _ in widths], [p[:-1] for p in probes],
                       {r["program"]: r["value"] for r in row["results"]})
        row["fingerprint"] = fingerprint
        for variant in stats["captured_variants"]:
            key = CONFIG[name], json.dumps(variant, sort_keys=True)
            recaptures += key in seen
            seen.add(key)
        if previous is not None:
            assert end["sequence"] == previous["sequence"] + 1, (end["sequence"], previous["sequence"])
            delta = {k: stats[k] - previous["execution"][k] for k in counters}
            assert min(delta.values()) >= 0 and delta["requests"] == 1, (panel, delta)
            assert delta["switches"] == int(CONFIG[name] != CONFIG[prev["name"]]), (panel, delta)
            assert delta["captures"] == len(stats["captured_variants"])
            launches = len(widths) if widths else len(tokens) - 1
            assert delta["captures"] + delta["replays"] + delta["direct"] == launches, (panel, name, delta, launches)
            assert delta["direct"] == (0 if graph else launches)
            row["delta"] = delta
            totals.update(delta)
            revision = lambda n: n if n in ("C", "D") else None
            hit = (row["prompt"] == prev["prompt"] and revision(name) == revision(prev["name"])
                   and ("plain" in MODES[name]) == ("plain" in MODES[prev["name"]]))
            assert usage["cached_tokens"] == (usage["prompt_tokens"] if hit else 0), (panel, name, usage)
            if panel == "control":
                controls.append((name, delta["captures"], delta["evictions"], usage["cached_tokens"]))
            if panel.count("/") == 2:
                assert delta["captures"] == 0 and delta["evictions"] == 0, (panel, delta)
        prev, previous = row, end
    # Both probes use identical input and descriptor, including the alias.
    # Verify the measurements were reinitialized, not cumulatively replayed.
    p0 = [outputs(r)[2][0][1:-1] for r in by_panel["probes"] if CONFIG[r["name"]] == "read0"]
    assert p0[0] == p0[1] == p0[2], p0
    if graph:
        assert [x[1] for x in controls] == [1, 1, 0, 1, 0, 0, 1], controls
        assert [r["delta"]["captures"] for r in by_panel["probes"]] == [1, 1, 0, 0]
    print(path, "captured" if graph else "direct", "jobs", len(rows), "after first", dict(totals))
    print("control (mode, captures, evictions, cached)", controls)
    print("recaptures", recaptures, "of", len(seen) + recaptures, "captures incl first",
          "device free bytes range", min(memory), max(memory))
    print("cache panel pairs jobs queue_mean_ms run_mean_ms first_text_median_ms wall_mean_ms pooled_tokens_s")
    for cache in ("warm", "cold"):
        for panel in PANELS:
            pairs = [by_panel[f"{direction}/{cache}/{panel}"] for direction in ("forward", "reverse")]
            if panel.startswith("concurrent"):
                for pair in pairs:
                    assert max(r["start_ns"] for r in pair) < min(r["end_ns"] for r in pair), panel
            jobs = [r for pair in pairs for r in pair]
            span = sum(max(r["end_ns"] for r in pair) - min(r["start_ns"] for r in pair) for pair in pairs)
            print(cache, panel, len(pairs), len(jobs), *[round(v, 3) for v in (
                mean(r["terminal"]["queue_us"] for r in jobs) / 1000,
                mean(r["terminal"]["run_us"] for r in jobs) / 1000,
                median(r["first_ns"] - r["start_ns"] for r in jobs) / 1e6,
                mean(r["end_ns"] - r["start_ns"] for r in jobs) / 1e6,
                sum(r["terminal"]["usage"]["completion_tokens"] for r in jobs) * 1e9 / span)])
    return graph, [r["fingerprint"] for r in rows]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("prepare")
    live = commands.add_parser("run")
    live.add_argument("--url", required=True)
    live.add_argument("--token", required=True, help="disposable operator token on isolated test server")
    live.add_argument("--model", type=Path, required=True)
    verify = commands.add_parser("check")
    verify.add_argument("first", type=Path)
    verify.add_argument("second", type=Path, nargs="?")
    args = parser.parse_args()
    if args.command == "prepare":
        prepare()
    elif args.command == "run":
        run(args)
    else:
        graph, first = check(args.first)
        if args.second:
            alt, second = check(args.second)
            assert graph != alt, "expected one graph and one direct panel"
            for i, (x, y) in enumerate(zip(first, second, strict=True)):
                assert x == y, f"output mismatch at request {i}"
            print("Matched raw token IDs, rendered digests, verification widths, probe values and aggregates")


if __name__ == "__main__":
    main()
