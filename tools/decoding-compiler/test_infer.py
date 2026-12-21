import json
import unittest
from unittest.mock import patch

from infer import Client, TransportError, _events


def record(kind, seq, invocation="a", **fields):
    return b"data: " + json.dumps(dict(type=kind, id=invocation, seq=seq, **fields)).encode()


class StreamTests(unittest.TestCase):
    start = record("inference.start", 0)

    def test_unicode_and_sequence(self):
        lines = [b"event: inference.start", self.start, b"",
                 record("text.delta", 1, text="λ🙂"),
                 record("inference.complete", 2)]
        self.assertEqual([e.get("text") for e in _events(lines)], [None, "λ🙂", None])

    def test_require_terminal_and_owner(self):
        for lines in ([], [self.start]):
            with self.assertRaises(TransportError):
                list(_events(lines))
        for lines in ([record("text.delta", 0)], [self.start, self.start],
                      [self.start, record("text.delta", 1, "b")],
                      [self.start, record("inference.complete", 2)]):
            with self.assertRaises(ValueError):
                list(_events(lines))
        with self.assertRaisesRegex(RuntimeError, "interrupted"):
            list(_events([self.start, record("inference.error", 1, message="interrupted")]))

    def test_preserve_logits_probe_descriptor_and_detail(self):
        probe = dict(program="Margins", revision=9, site="target_projection",
                     counter="rows", histogram="gap", edges=[0.25, 1.0])
        frames = list(_events([
            record("inference.start", 0, probes=[probe]),
            record("program.event", 1, channel="closeChoice", value=dict(head=1, row=0, gap=0.125)),
            record("program.result", 2, probe=probe, device_lost=2, lost=1, probe_complete=True),
            record("inference.complete", 3),
        ]))
        self.assertEqual(frames[0]["probes"], [frames[2]["probe"]])
        self.assertEqual(frames[1]["value"], dict(head=1, row=0, gap=0.125))
        self.assertEqual((frames[2]["lost"], frames[2]["device_lost"]), (1, 2))

    def test_install_pins_dependencies(self):
        client = Client("http://127.0.0.1", "fixture")
        with patch.object(client, "register", return_value={"ref":"P@5"}), \
                patch.object(client, "publish", return_value={"ref":"M@6"}) as publish:
            pins = client.install({"programs":[{"name":"P"}],
                                   "modes":[{"name":"M", "programs":["P", "Q@2"]}]})
            publish.assert_called_once_with("M", ["P@5", "Q@2"])
            self.assertEqual(pins, {"M":"M@6"})


if __name__ == "__main__":
    unittest.main()
