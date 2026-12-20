"""Synthetic direct-stream controls for the offline reducer. No CUDA timing claims."""
from contextlib import redirect_stdout
from io import StringIO
import json
from unittest import TestCase
from unittest.mock import Mock

import switch


def fixture():
    rows = []
    # Cold calls for seed, control, probes, ordinary and prime, in that order.
    startup = iter([True, False, True, False, False, True, True, False, True,
                    False, False, False, False, True, False, False, True, False])
    order = direct = changes = 0
    last = None
    for panel, concurrent, jobs in switch.schedule():
        members = []
        for name, prompt, warmup in jobs:
            order += 1
            slot = switch.CONFIG[name]
            changes += int(last is not None and last != slot)
            last = slot
            plain = "plain" in switch.MODES[name]
            direct += 31 if plain else 8
            # The seed uses prompt 1. The first test and every prime use 0.
            if panel.startswith("prime/"):
                cold = rows[-1]["prompt"] != 0
            elif "/" in panel:
                cold = "/cold/" in panel
            else:
                cold = next(startup)
            hit = 0 if cold else 36
            events = [["audit", "delivery_id", [i, i]] for i in range(32)]
            if not plain:
                events += [["audit", "round_end", [4, 0]]] * 8
            if name in ("Read0", "Read1", "Alias0"):
                events.append([switch.MODES[name][1], "activation_summary",
                               [int(name == "Read1"), 2, 32, 32, 0, 1., 9]])
                if cold:
                    events.append([switch.MODES[name][1], "activation_summary",
                                   [int(name == "Read1"), 0, 36, 36, 0, 1., 9]])
            results = [dict(program=p, revision=9, lost=0, dropped=0,
                            value={"hits": 1, "errors": 0} if p == "expert-count" else {})
                       for p in switch.MODES[name] + ["audit"]]
            stats = dict(requests=order, switches=changes, direct=direct, captures=0,
                         retired_graphs=0, replays=0, evictions=0, cached_tokens=hit,
                         resident_configs=2, resident_graphs=0, free_bytes=1, total_bytes=2,
                         captured_variants=[])
            end = dict(id=str(order), mode_revision=7, sequence=order, queue_us=1, run_us=8,
                       usage=dict(prompt_tokens=36, completion_tokens=32, cached_tokens=hit),
                       execution=stats)
            members.append(dict(panel=panel, prompt=prompt, name=name, mode=name+"@7", warmup=warmup,
                                start_ns=10, first_ns=20, end_ns=30, terminal=end,
                                digest="example", results=results, events=events))
        rows.extend(members)
    return rows


def reduce(rows):
    log = Mock()
    log.read_text.return_value = "\n".join(map(json.dumps, rows))
    with redirect_stdout(StringIO()):
        return switch.check(log)


class ReducerTests(TestCase):
    def test_full_direct_fixture(self):
        graph, fingerprints = reduce(fixture())
        self.assertFalse(graph)
        self.assertEqual(len(fingerprints), 114)

    def test_lost_revision_and_stale_checkpoint(self):
        for field, wrong in (("mode_revision", 8), ("sequence", 0)):
            rows = fixture()
            rows[2]["terminal"][field] = wrong
            with self.assertRaises(AssertionError):
                reduce(rows)
        rows = fixture()
        # The two keys agree, but the transition to C must recompute the prefix.
        for group in ["execution", "usage"]:
            rows[5]["terminal"][group]["cached_tokens"] = 36
        with self.assertRaises(AssertionError):
            reduce(rows)

    def test_equal_text_does_not_hide_wrong_id_or_layer(self):
        rows = fixture()
        rows[4]["events"][0][2][1] += 1
        with self.assertRaises(AssertionError):
            reduce(rows)
        rows = fixture()
        rows[9]["events"][-1][2][0] += 1
        with self.assertRaises(AssertionError):
            reduce(rows)
