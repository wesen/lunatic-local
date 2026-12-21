"""Negative controls exercise the same joins used by the Spark report."""
from copy import deepcopy
import unittest

import measure


class Checks(unittest.TestCase):
    def setUp(self):
        self.original = measure.group(measure.load(measure.ARCHIVE))["base"]
        self.current = deepcopy(self.original)
        self.key = next(iter(self.current))
        self.trial = self.current[self.key]

    def test_identical_pair(self):
        pair = measure.compare(self.original, self.current)
        self.assertEqual(pair["http_gain_pct"], [0, 0, 0])
        self.assertAlmostEqual(pair["before"]["http"], 110.872, places=3)
        self.assertFalse(pair["failures"])

    def issue(self):
        pair = measure.compare(self.original, self.current)
        self.assertNotIn("http_gain_pct", pair)
        fault, = pair["failures"]
        self.assertEqual(fault["key"], self.key)
        return fault

    def test_changed_plan_with_equal_outputs(self):
        self.trial["rounds"][0]["requested"] = 4
        pair = measure.compare(self.original, self.current)
        self.assertFalse(pair["failures"])
        self.assertEqual(pair["different_plan_keys"], [self.key])

    def test_first_difference(self):
        self.trial["ids"][1] += 1
        self.assertEqual(self.issue()["index"], 1)

    def test_prefix_hit(self):
        self.trial["cached"] -= 1
        self.assertEqual(self.issue()["reason"], "cache or prompt")

    def test_missing_completion(self):
        del self.trial["finish"]
        self.assertEqual(self.issue()["reason"], "missing or incomplete")

    def test_missing_row(self):
        del self.current[self.key]
        self.assertEqual(self.issue()["reason"], "missing or incomplete")

    def test_loss(self):
        self.trial["complete_ids"] = False
        self.assertEqual(self.issue()["reason"], "missing or incomplete")

    def test_unequal_prompt_hash(self):
        self.trial["prompt_hash"] = "changed"
        self.assertEqual(self.issue()["reason"], "input")


if __name__ == "__main__":
    unittest.main()
