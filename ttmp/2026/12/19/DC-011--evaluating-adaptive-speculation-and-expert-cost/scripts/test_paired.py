"""No server needed. Check the exposure boundary, trial alignment and estimator."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import paired
import estimate


def synthetic_events():
    # A real request may delivery-stop before a complete verified block is published.
    rows = [
        ("delivery", [0, 1]), ("delivery_id", [0, 12]),
        ("delivery", [1, 6]), ("delivery_id", [1, 44]),
        ("round_end", [8, 8, 8, 4, 5, 1, 1, 13, 1, 10, 12]),
        ("request_end", [2, 10, 1]),
        ("select_verify_width", [8, 8, 2, 1, .5, 0, 0, 0]),
        ("expert_launch", [8, 8, 3, 5, 3, 5, 0])]
    return [dict(request=1, hook=h, values=v) for h,v in rows]


def observation(qid, phase, family, arm):
    width = 4 if arm == "probe4" else 8
    trial = dict(id=qid, phase=phase, family=family, arm=arm, tokens=3, ids=[1,2,3],
                 elapsed_ns=12, service_us=9, send_ns=[3, 6, 9], gaps_ns=[5], first_content_ns=2,
                 prompt=9, cached=9, digest="synthetic", finish="length", stats={})
    trial["prime"] = {k:trial[k] for k in ("digest","finish","tokens","prompt")}
    trial["rounds"] = [dict(position=9, available=8, width=width, requested=width, confidence=2, p_min=.8,
                            distinct4=8, distinct8=width+4, groups4=8, groups8=width+4, control_ns=2,
                            elapsed_us=width, callback_count=2, ema=2.5, last_width=0, last_distinct=0,
                            last_groups=0)]
    return trial


class Checks(unittest.TestCase):
    def test_history_program_must_run_both_handlers(self):
        row = observation(1, "forward", "A", "route")
        row["stats"] = dict(record=dict(calls=8, generated=8), policy=dict(calls=2, generated=0))
        estimate.check_invocations(row)
        row["stats"]["policy"]["calls"] = 1
        with self.assertRaisesRegex(ValueError, "inactive"):
            estimate.check_invocations(row)

    def test_capture(self):
        result = paired.summarize(synthetic_events(), "probe8")
        self.assertEqual(result["ids"], [12,44])
        self.assertEqual(result["rounds"][0]["distinct8"], 5)
        for index, field in ((1, 0), (7, 0), (7, -1)):
            events = synthetic_events()
            events[index]["values"][field] += 1
            with self.assertRaises(ValueError):
                paired.summarize(events, "probe8")

    def test_fit_never_uses_future_or_evaluation_features(self):
        with TemporaryDirectory() as folder:
            folder = Path(folder)
            design = dict(families=[dict(family="A", tune=1, test=2)], probe_widths=[4,8])
            paired.write(folder / "schedule.json", design)
            paired.write(folder / "probe-manifest.json", dict(schedule=paired.digest(folder / "schedule.json")))
            data = [observation(*key) for key in paired.schedule(design,"probe")]
            # Unsuitable validation rows would fail the tuning join if read.
            data[-1]["rounds"][0]["distinct8"] = -1
            (folder / "probes.jsonl").write_text("".join(json.dumps(r)+"\n" for r in data))
            policies = estimate.fit(folder)
            self.assertNotIn("last_distinct", policies["no-route"])
            self.assertIn("last_distinct", policies["route"])
            self.assertTrue(all("absolute" not in p and "marginal" not in p for p in policies.values()))
            with self.assertRaisesRegex(ValueError, "top-eight"):
                estimate.matched(data,"test")

    def test_exclude_different_prefix_but_keep_valid_pairs(self):
        data = [observation(i,"tune",str(i),arm) for i in (1,2) for arm in ("probe4","probe8")]
        data[1]["ids"][0] = 10
        pairs, audit = estimate.matched(data,"tune")
        self.assertEqual(audit["different_prefix"], 1)
        self.assertEqual(audit["paired"], 1)
        self.assertEqual([p["id"] for p in pairs],[2,2])
        data[0]["rounds"][0]["last_distinct"] = 8
        with self.assertRaisesRegex(ValueError, "wrong preceding launch"):
            estimate.matched(data,"tune")

    def test_paired_interval_and_mismatch(self):
        design = dict(families=[dict(family="A",test=1),dict(family="B",test=2)],
                      arms=["base","plain"], request=dict(seed=42), qualification="synthetic")
        data = [observation(*key) for key in paired.schedule(design,"evaluate")]
        for r in data:
            if r["arm"] == "plain":
                r["elapsed_ns"] *= 2
        data[0]["ids"][1] = 5
        data[-1]["cached"] = 0
        result = estimate.reduce(data,design)
        self.assertEqual(result["arms"]["plain"]["relative"]["http"],[-50., -50., -50.])
        self.assertEqual(result["divergences"][0]["index"],1)
        self.assertEqual(len(result["warnings"]),1)


if __name__ == "__main__":
    unittest.main()
