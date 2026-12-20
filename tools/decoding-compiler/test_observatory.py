"""Run from this directory with python3 -B -m unittest test_observatory."""

import json
import unittest
import tempfile
import io
from contextlib import redirect_stdout
from capture import capture
from ast import literal_eval
from pathlib import Path

from observatory import ARMS, Capture, compare, load, panel, timeline


ROOT = Path(__file__).resolve().parents[2]
SCRIPTS, = (ROOT / "ttmp/2026/12/19").glob("DC-011*/scripts")


def example(request=1, feedback=True):
    # The first round rejects everything, the second produces two candidates
    # with just one remaining output slot. Counter baselines need not be zero.
    schema = json.loads((ROOT / "crates/inference-programs/schema.json").read_text())
    programs = [dict(name="trace", revision=5, hooks=["request_start", "width_decision", "round_end"])]
    if feedback:
        programs.append(dict(name="feedback", revision=7, hooks=["select_verify_width"]))
    manifest = dict(workload="priority-queue", model="q4", draft="dflash2", schema=schema,
                    policy="feedback" if feedback else "native")
    stats = dict(name="trace", revision=5, generated=41, lost=3, queued=0)
    records = [dict(kind="start", version=1, manifest=manifest, stats=stats, programs=programs)]
    events = []

    def emit(hook, *values):
        events.append(dict(hook=hook, values=list(values), request=request,
                           sequence=stats["generated"] + len(events) + 1))

    emit("request_start", 10, 3, 0)
    emit("prefill_end", 10, 10, 50)
    emit("sample_end", 0, 0)
    emit("draft_end", 10, 8)
    for pos, produced, ema in [(10, 1, 3.5), (11, 2, 2.45)]:
        proposal = 4 if feedback and pos == 11 else 0
        width = proposal or 8
        emit("width_decision", pos, 8, ema, 64, 0, 0, 0, 8, proposal, width, 7 if feedback else 0, 0)
        emit("verify_end", pos, width, width, produced, produced - 1, 1)
        for offset in range(produced):
            emit("sample_end", pos - 9 + offset, 0)
        emit("draft_end", pos + produced, 8)
        emit("round_end", width, width, produced - 1, produced, 1, pos, pos + produced,
             12 - pos, produced, 1, 1, 123, 456)
    for expert in range(8):
        emit("expert_dispatch", 0, expert, 4, 2, 4, 0, 0, 0)
    emit("request_end", 3, 400, 1)
    for chunk in (events[:5], events[5:]):
        records.append(dict(kind="page", name="trace", revision=5, lost=3, events=chunk))
    final = dict(stats, generated=stats["generated"] + len(events))
    records.append(dict(kind="end", stats=final, output=dict(digest="abc", tokens=3),
                        programs=[p.copy() for p in programs]))
    return records


def values(records, hook):
    return [e["values"] for p in records[1:-1] for e in p["events"] if e["hook"] == hook]


class CaptureTests(unittest.TestCase):
    def test_live_snapshot_and_quiescence(self):
        rows = example()
        self.assertIn("missing capture end", timeline(rows[:2]))
        self.assertFalse(Capture(rows).issues)
        report = timeline(rows)
        for text in ("feedback replay matched 2", "observations=4", "hits=32", "rounds=2",
                     "lost=0 queued=0", "cached", "digest"):
            self.assertIn(text, report)
        self.assertNotIn("schema", report)

    def test_replay_and_workload_comparison(self):
        rows = example()
        other = example(request=21, feedback=False)
        self.assertIn("position=11 decision proposed 4 -> 0", compare(rows, other))
        other[0]["manifest"]["workload"] = "other"
        self.assertIn("different workloads", compare(rows, other))
        values(rows, "width_decision")[1][8] = 0
        self.assertIn("feedback replay mismatch position=11", timeline(rows))

    def test_first_difference_ignores_time_and_request_id(self):
        rows = example()
        other = example(request=22)
        values(other, "round_end")[0][-1] += 1
        self.assertIn("none in observed rounds", compare(rows, other))
        values(other, "round_end")[-1][4] = 0
        self.assertIn("resolution callback_count", compare(rows, other))
        values(other, "round_end")[0][10] = 0
        values(other, "verify_end")[0][-1] = 0
        self.assertIn("position=10 launch graph", compare(rows, other))
        values(other, "width_decision")[0][2] = 2.5
        self.assertIn("position=10 input ema", compare(rows, other))

    def test_refuse_incomplete_comparisons(self):
        for defect in ("request_end", "width_decision", "round_end", "draft_end", "verify_end"):
            with self.subTest(defect=defect):
                partial = example()
                partial[2]["events"].remove(next(e for e in partial[2]["events"] if e["hook"] == defect))
                self.assertIn("INCOMPLETE comparison", compare(example(), partial))
                self.assertIn("queue accounting mismatch", timeline(partial))
        partial = example()
        partial[1]["events"][1]["sequence"] += 1
        self.assertIn("sequence gap", timeline(partial))
        partial = example()
        partial[-1]["programs"][1]["revision"] += 1
        self.assertIn("final attachment revision", timeline(partial))
        partial = example()
        partial[-1]["stats"]["revision"] += 1
        self.assertIn("final attachment revision", timeline(partial))
        partial = example()
        values(partial, "width_decision")[1][10] += 1
        self.assertIn("unknown width selector revision", timeline(partial))
        partial = example()
        partial[-1]["stats"]["generated"] += 2
        partial[-1]["stats"]["lost"] += 1
        partial[-1]["stats"]["queued"] += 1
        self.assertIn("lost or undrained", timeline(partial))
        self.assertNotIn("queue accounting mismatch", timeline(partial))


    def test_collector_live_and_offline_use_same_records(self):
        records = example()
        pages = iter(records[1:-1])
        stats = iter((records[0]["stats"],records[-1]["stats"]))
        def ctl(action,*args):
            if action == "inspect":
                return next(stats)
            if action == "list":
                return records[0]["programs"]
            self.assertEqual(action,"drain")
            return {k:v for k,v in next(pages, {"events":[]}).items() if k != "kind"}
        with tempfile.TemporaryDirectory() as directory, redirect_stdout(io.StringIO()) as output:
            dest = Path(directory)/"trace.jsonl"
            captured = capture(ctl,"trace",dest,records[0]["manifest"],
                               lambda:records[-1]["output"],live=True)
            self.assertEqual(captured,load(dest))
            self.assertTrue(output.getvalue().endswith(timeline(captured)+"\n"))
            self.assertFalse(Capture(captured).issues)

    def test_live_spark_captures(self):
        directory, = (ROOT / "ttmp/2026/12/19").glob("DC-012*/scripts/captures")
        native, feedback, fixed = [load(directory / (name + ".jsonl")) for name in ("native", "feedback", "four")]
        for record in (native, feedback, fixed):
            current = Capture(record)
            self.assertFalse(current.issues)
            self.assertEqual(len(current.gaps), current.service["sent"] - 1)
        self.assertIn("feedback replay matched 18 decisions",timeline(feedback))
        self.assertIn("same applied widths",compare(native,feedback))
        self.assertIn("first applied width change position=36 8 -> 4",compare(native,fixed))
        values(feedback, "delivery")[0][0] += 1
        self.assertIn("delivery sequence disagrees",timeline(feedback))


class PanelTests(unittest.TestCase):
    def test_archived_reductions(self):
        for dataset, report in (("pilot", "summary"), ("paired", "paired")):
            with self.subTest(dataset=dataset):
                reference = (SCRIPTS / f"{report}.txt").read_text().splitlines()
                rows = load(SCRIPTS / f"{dataset}.jsonl")
                output = panel(rows).splitlines()
                self.assertIn(f"total={len(rows)} measured=156", output[0])
                hits = literal_eval(reference[2].removeprefix("full hits by arm "))
                for line in reference[6:6 + len(ARMS)]:
                    arm, tokens, seconds, rate, delta, same_plain, same_base = line.split()
                    actual = next(l.split() for l in output if l.startswith(arm + " "))
                    self.assertEqual(list(map(float, actual[1:])), [
                        26, float(tokens), float(seconds), float(rate), float(delta),
                        hits[arm], float(same_plain), float(same_base), 0])
                category = next(i for i, l in enumerate(reference) if l.startswith("category,"))
                for line in reference[category + 1:]:
                    name, *rates = line.split()
                    actual = next(l.split()[2:] for l in output if l.split()[1] == name)
                    self.assertEqual(list(map(float, actual)), list(map(float, rates)))

    def test_keep_mismatches_and_reject_partial_pairs(self):
        rows = load(SCRIPTS / "paired.jsonl")
        changed = next(r for r in rows if r["phase"] == "forward" and r["arm"] == "groups")
        changed["finish"] = "stop"
        self.assertIn("output mismatch vs plain 81 forward groups", panel(rows))
        with self.assertRaisesRegex(ValueError, "missing"):
            panel(rows[:-1])
        with self.assertRaisesRegex(ValueError, "duplicate"):
            panel(rows + rows[:1])


if __name__ == "__main__":
    unittest.main()
