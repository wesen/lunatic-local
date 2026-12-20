"""DC-011. Run freeze, probe, fit, evaluate and report in that order. See 03-protocol.md."""
from collections import defaultdict
from hashlib import sha256
from pathlib import Path
import argparse
import json
import subprocess

SOURCE = "fd2c1cd7d2201ef71db4c5f4e455008f017967bf"
DIGEST = "4b6d33e79484f9841c487ee87d1cf6aa8c6066f61d5d482ff09e5a007fafdf04"
TEMPLATE = dict(model="q4", temperature=0, seed=42, max_tokens=64, reasoning_effort="none")
ARMS = ("plain", "base", "compiled", "loaded", "emit", "four", "eight", "twelve", "sixteen",
        "confidence", "lookahead", "no-route", "route", "shuffled")
WIDTHS = dict(four=4, eight=8, twelve=12, sixteen=16)
# Queue per revision. 64 sends, 64 IDs, up to 63 rounds and a request end on record.
# The probe uses a separate queue for selectors and launches. Neither requires live polling.
EVENTS = {
    "delivery": "index elapsed_ns",
    "delivery_id": "index token_id",
    "round_end": "position width requested matched produced callback_count remaining next_position graph elapsed_us control_ns",
    "request_end": "sent elapsed_us outcome",
    "expert_launch": "position width distinct4 distinct8 groups4 groups8 errors",
    "select_verify_width": "position available ema confidence p_min last_distinct last_groups last_width",
}


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def write(path, data):
    with path.open("x") as f:
        json.dump(data, f, indent=2, sort_keys=True)
        f.write("\n")


def read(path):
    return json.loads(path.read_text())


def questions(path):
    if digest(path) != DIGEST:
        raise ValueError("Spec-Bench digest disagrees with 01-panel.py")
    return {r["question_id"]: r for r in map(json.loads, path.read_text().splitlines())}


def freeze(rows):
    by_category = defaultdict(list)
    for qid, row in rows.items():
        by_category[row["category"]].append(qid)
    families = []
    for category, ids in by_category.items():
        pilot, *rest = ids
        tune, test = sorted(rest, key=lambda i: sha256(str(i).encode()).digest())[:2]
        families.append(dict(family=category, pilot=pilot, tune=tune, test=test))
    used = [rows[f[k]]["turns"][0] for f in families for k in ("pilot", "tune", "test")]
    if len(set(used)) != len(used):
        raise ValueError("repeated first turn across splits")
    return dict(revision=SOURCE, sha256=DIGEST, request=TEMPLATE, families=families,
                arms=ARMS, events=EVENTS, probe_widths=[4, 8],
                order="rotate by family then reverse", cache="immediate same-arm prime",
                uncertainty="95% paired family bootstrap", qualification="diagnostic only, DC-013")


def emit(hook):
    return "emit(" + ", ".join("r." + field for field in EVENTS[hook].split()) + ")"


def observer(hook):
    return f'on("{hook}", r => {emit(hook)})\n'


def selector(lines):
    return 'on("select_verify_width", r => {\n  ' + "\n  ".join(lines) + "\n})\n"


def cap(width):
    return [f"if (r.has({w})) return r.pick({w})" for w in (16, 12, 8) if w <= width] + ["return r.pick(4)"]


def adaptive(condition):
    return selector(cap(16)[:2] + [f"if ({condition}) return r.pick(4)", "return r.pick(8)"])


def sources():
    examples = Path("tools/decoding-compiler/programs")
    src = {k: (examples / (name + ".ts")).read_text()
           for k, name in (("plain", "plain"), ("emit", "native"))}
    # Keep the native and confidence thresholds exactly as authored in the existing rules.
    for k, name in (("loaded", "native"), ("confidence", "confidence")):
        src[k] = "\n".join(l for l in (examples / (name + ".ts")).read_text().splitlines()
                           if "emit(" not in l) + "\n"
    src["compiled"] = selector([f"if (r.compiled == {w}) return r.pick({w})" for w in (16, 12, 8)]
                               + ["return r.pick(4)"])
    for name, width in WIDTHS.items():
        src[name] = selector(cap(width))
    src["record"] = "".join(observer(k) for k in ("delivery", "delivery_id", "round_end", "request_end"))
    for width in (4, 8):
        src[f"probe{width}"] = selector([emit("select_verify_width")] + cap(width)) + observer("expert_launch")
    return src


def compile_programs(folder, stage, src):
    # Compile every selector with the production parser and schema in one Node process.
    code = """
      import {compile} from './tools/decoding-compiler/programs.mjs'
      import {readFileSync} from 'node:fs'
      const artifacts = {}
      for (const [name, source] of Object.entries(JSON.parse(readFileSync(0, 'utf8'))))
        artifacts[name] = compile(source, name + '.ts')
      console.log(JSON.stringify(artifacts))
    """
    artifacts = json.loads(subprocess.check_output(["node", "--input-type=module", "-e", code],
                                                  text=True, input=json.dumps(src)))
    bundle = {}
    for name, artifact in artifacts.items():
        path = folder / ("dc11-" + name + ".json")
        write(path, artifact)
        bundle[name] = dict(source=src[name], sha256=digest(path))
    write(folder / (stage + "-programs.json"), bundle)


def schedule(design, stage):
    if stage == "probe":
        for split in ("tune", "test"):
            for i, family in enumerate(design["families"]):
                for width in design["probe_widths"][::(-1 if i % 2 else 1)]:
                    yield family[split], split, family["family"], "probe" + str(width)
    else:
        arms = design["arms"]
        for i, family in enumerate(design["families"]):
            order = arms[i:] + arms[:i]
            for phase, selected in (("forward", order), ("reverse", order[::-1])):
                for arm in selected:
                    yield family["test"], phase, family["family"], arm


def collect(ctl, name):
    stats = ctl("inspect", name)
    events = []
    while len(events) < stats["queued"]:
        page = ctl("drain", name)
        if page["revision"] != stats["revision"] or not page["events"]:
            raise ValueError("revision changed during drain or missing page")
        events.extend(page["events"])
    if (stats["lost"] or stats["dropped"] or stats["generated"] != len(events)
            or any(e["sequence"] != i for i, e in enumerate(events, 1))):
        raise ValueError("observer loss or noncontiguous page sequence")
    return {k: stats[k] for k in ("revision", "execution_ns", "generated", "calls")}, events


def summarize(events, arm):
    groups = defaultdict(list)
    if len({e["request"] for e in events}) != 1:
        raise ValueError("mixed request IDs")
    for event in events:
        hook = event["hook"]
        if arm == "emit" and hook == "select_verify_width":
            continue  # The native artifact emits its original four-field payload.
        groups[hook].append(dict(zip(EVENTS[hook].split(), event["values"], strict=True)))
    [end] = groups["request_end"]
    times, ids = groups["delivery"], groups["delivery_id"]
    if (end["outcome"] != 1 or len(times) != end["sent"] or len(ids) != len(times)
            or any(t["index"] != i or ids[i]["index"] != i for i, t in enumerate(times))):
        raise ValueError("missing delivery or incomplete request")
    rounds = groups["round_end"]
    if any(r["produced"] != r["matched"] + 1 or r["position"] + r["produced"] != r["next_position"]
           or r["callback_count"] > min(r["produced"], r["remaining"]) for r in rounds):
        raise ValueError("invalid round progress")
    if arm.startswith("probe"):
        for r, choice, launch in zip(rounds, groups["select_verify_width"], groups["expert_launch"], strict=True):
            if not (r["position"] == choice["position"] == launch["position"]
                    and r["width"] == launch["width"] and not launch["errors"]):
                raise ValueError("inconsistent launch label")
            r.update(choice, **launch)
    return dict(service_us=end["elapsed_us"], rounds=rounds, ids=[int(x["token_id"]) for x in ids],
                send_ns=[int(t["elapsed_ns"]) for t in times])


def trial(ctl, run, arm):
    revisions = {"record": "dc11-record.json"}
    if arm != "base":
        revisions["policy"] = "dc11-" + arm + ".json"
    attached = []
    try:
        for name, path in revisions.items():
            ctl("attach", name, path)
            attached.append(name)
        prime = run()
        for name, path in revisions.items():
            ctl("replace", name, path)
        reply = run()
        stats, events = {}, []
        for name in revisions:
            stats[name], page = collect(ctl, name)
            events.extend(page)
        return dict(**reply, **summarize(events, arm), stats=stats,
                    prime={k: prime[k] for k in ("digest", "tokens", "cached", "prompt", "finish")})
    finally:
        for name in reversed(attached):
            ctl("detach", name)


def acquire(stage, args):
    # Run on the server host, alongside capture.py and observatory.py from tools/decoding-compiler.
    from capture import Operator, chat
    ctl = Operator(args.binary, args.socket)
    if ctl("list"):
        raise ValueError("an exclusive server with no programs attached is required")
    rows = questions(args.questions)
    design = read(Path("schedule.json"))
    if json.loads(json.dumps(freeze(rows))) != design:
        raise ValueError("frozen schedule differs")
    bundle = read(Path("fixed-programs.json"))
    if stage == "evaluate":
        bundle.update(read(Path("fit-programs.json")))
    for name, info in bundle.items():
        if digest(Path("dc11-" + name + ".json")) != info["sha256"]:
            raise ValueError(f"artifact changed after freeze: {name}")
    manifest = dict(binary=digest(Path(args.binary)), weights=Path("dc11-weights.txt").read_text().splitlines(),
                    schedule=digest(Path("schedule.json")), programs={k: p["sha256"] for k,p in bundle.items()})
    write(Path(stage + "-manifest.json"), manifest)
    filename = "probes.jsonl" if stage == "probe" else "evaluations.jsonl"
    with Path(filename).open("x") as out:
        for index, (qid, phase, family, arm) in enumerate(schedule(design, stage)):
            body = dict(design["request"], messages=[dict(role="user", content=rows[qid]["turns"][0])])
            row = dict(id=qid, phase=phase, family=family, arm=arm)
            try:
                row.update(trial(ctl, lambda: chat(args.port, body), arm))
            except Exception as exc:
                row["error"] = str(exc)
                print("failure", row, flush=True)
                raise
            finally:
                out.write(json.dumps(row, separators=(",", ":")) + "\n")
                out.flush()
            print(index + 1, qid, phase, arm, row["tokens"], row["cached"], row["prompt"],
                  row["digest"][:12], flush=True)


def main():
    cli = argparse.ArgumentParser(description=__doc__)
    commands = cli.add_subparsers(dest="stage", required=True)
    prep = commands.add_parser("freeze")
    prep.add_argument("questions", type=Path)
    prep.add_argument("folder", type=Path)
    for stage in ("probe", "evaluate"):
        cmd = commands.add_parser(stage)
        cmd.add_argument("--binary", default="./lunatic-local")
        cmd.add_argument("--socket", default="private/operator11.sock")
        cmd.add_argument("--port", default=18764, type=int)
        cmd.add_argument("--questions", default=Path("dc11-questions.jsonl"), type=Path)
    for stage in ("fit", "report"):
        commands.add_parser(stage).add_argument("folder", type=Path)
    args = cli.parse_args()
    if args.stage == "freeze":
        design = freeze(questions(args.questions))
        args.folder.mkdir(exist_ok=True)
        compile_programs(args.folder, "fixed", sources())
        write(args.folder / "schedule.json", design)
    elif args.stage in ("probe", "evaluate"):
        acquire(args.stage, args)
    else:
        from estimate import fit, report
        if args.stage == "fit":
            compile_programs(args.folder, "fit", fit(args.folder))
        else:
            report(args.folder)


if __name__ == "__main__":
    main()
