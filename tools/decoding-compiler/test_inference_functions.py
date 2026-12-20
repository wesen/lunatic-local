"""Compile the authored DC-021 fixture, then exercise a deterministic event source."""
from concurrent.futures import CancelledError
from io import BytesIO
import json
from pathlib import Path
import subprocess
from threading import Event
import unittest
from unittest.mock import patch

from infer import Client, TransportError
from inference_functions import Functions


def reply(accepted=2, *, review=False):
    program = "ReviewStats__2" if review else "ReviewStats"
    return [
        dict(type="inference.start"),
        dict(type="text.delta", text="café "),
        dict(type="program.event", channel="test", program=program, value={"sent": 99}),
        dict(type="text.delta", text="— 東京"),
        dict(type="program.result", program=program,
             value=dict(accepted=accepted, sent=14, path=2 if review else 1)),
        dict(type="inference.complete", usage=dict(prompt_tokens=24, completion_tokens=14,
                                                   total_tokens=38, cached_tokens=0)),
    ]


def wire(events):
    data = [json.dumps(event).encode() for event in events]
    response = BytesIO(b"".join(b"data: " + row + b"\n\n" for row in data))
    response.status = 200
    return response


class ScriptedClient:
    """Each call consumes one SDK stream and records closure even on cancellation."""

    def __init__(self, *responses):
        self.responses = iter(responses)
        self.calls = []
        self.closed = 0

    def infer(self, **params):
        self.calls.append(params)
        response = next(self.responses)
        try:
            for i, event in enumerate(response):
                if isinstance(event, Exception):
                    raise event
                yield dict(event, id=str(len(self.calls)), seq=i)
        finally:
            self.closed += 1


class InferenceFunctionsTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        here = Path(__file__).resolve().parent
        fixture = next((here.parents[1] / "ttmp/2026/12/20").glob("DC-021*/scripts/review.inference"))
        cls.document = json.loads(subprocess.check_output(["node", here / "inference.mjs", fixture]))
        cls.example = json.loads(subprocess.check_output(
            ["node", here / "inference.mjs", here / "programs/code.inference"]))

    def setup_runner(self, *scripts, cancelled=None):
        self.client = ScriptedClient(*scripts)
        pins = {"DraftCode": "DraftCode@7", "ReviewCode": "ReviewCode@8"}
        runner = Functions(self.client, self.document, pins, cancelled=cancelled)
        pins["DraftCode"] = "DraftCode@40"
        return runner

    def test_one_generation_and_input_as_data(self):
        payload = 'input"} generate {retry = 100}'
        runner = self.setup_runner(reply())
        output = runner.call("Draft", input=payload)
        self.assertEqual(output["text"], "café — 東京")
        self.assertEqual(output["metrics"], dict(accepted=2, sent=14, path=1))
        self.assertEqual(output["usage"]["completion_tokens"], 14)
        self.assertEqual(self.client.calls, [
            dict(mode="DraftCode@7", model="default", parameters=dict(temperature=0, max_tokens=32),
                 messages=[dict(role="system", content="Write only Rust code."),
                           dict(role="user", content=payload)])])
        self.assertEqual(self.client.closed, 1)

    def test_original_example_returns_nested_histogram_and_uses_model(self):
        metrics = dict(accepted=2, evaluated=8, latency_by_width={"8": {"713": 1}})
        events = reply()
        events[4] = dict(type="program.result", program="AcceptanceMetrics", value=metrics)
        client = ScriptedClient(events)
        result = Functions(client, self.example, {"FastCode": "FastCode@5"}).call(
            "GenerateCode", input="Write a Rust identity function.")
        self.assertEqual(result["metrics"], metrics)
        self.assertEqual(client.calls[0]["model"], "qwen4")
        self.assertEqual(client.calls[0]["parameters"], dict(temperature=0.6, max_tokens=2048))

    def test_checked_inputs_before_network(self):
        runner = self.setup_runner()
        for inputs in ({}, {"input": 42}, {"input": "", "extra": "unexpected"}):
            with self.assertRaises(ValueError):
                runner.call("Draft", **inputs)
        with self.assertRaisesRegex(ValueError, "unknown inference"):
            runner.call("Other", input="x")
        with self.assertRaisesRegex(ValueError, "exact revision"):
            Functions(self.client, self.document, {"DraftCode": "DraftCode"})
        self.assertEqual(self.client.calls, [])

    def test_complete_then_route_using_scalar_and_specialized_name(self):
        for hits in (0, 2):
            runner = self.setup_runner(reply(hits), reply(review=bool(hits)))
            out = runner.call("Revise", input="first", instruction="second")
            second = self.client.calls[1]
            self.assertEqual(second["mode"], "ReviewCode@8" if hits else "DraftCode@7")
            self.assertEqual(second["messages"], [dict(role="system", content="second"),
                                                  dict(role="user", content=out["original"])])
            self.assertEqual(out["original_metrics"]["accepted"], hits)
            self.assertEqual(out["metrics"]["path"], 2 if hits else 1)
            self.assertEqual(self.client.closed, 2)

    def test_only_retry_pre_stream_transport_failure_and_stop_at_bound(self):
        runner = self.setup_runner([TransportError()], reply(), reply(review=True))
        runner.call("Revise", input="x", instruction="y")
        self.assertEqual(len(self.client.calls), 3)
        self.assertEqual(self.client.calls[0], self.client.calls[1])
        self.assertNotIn("retry", self.client.calls[0]["parameters"])
        runner = self.setup_runner([TransportError()], [TransportError()])
        with self.assertRaises(TransportError):
            runner.call("Revise", input="x", instruction="y")
        self.assertEqual(len(self.client.calls), 2)
        runner = self.setup_runner([TransportError()])
        with self.assertRaises(TransportError):
            runner.call("Draft", input="x")
        self.assertEqual(len(self.client.calls), 1)

    def test_a_started_stream_and_non_transport_errors_never_retry(self):
        for stream, error in [
            (reply()[:1] + [TransportError()], TransportError),
            (reply()[:-1] + [TransportError()], TransportError),
            ([RuntimeError("permission denied")], RuntimeError),
            (reply()[:2] + [RuntimeError("inference.error")], RuntimeError),
            (reply()[:-1], ValueError),
            (reply()[:4] + reply()[-1:], ValueError),
            (reply()[:5] + reply()[4:], ValueError),
            (reply(True), ValueError),
        ]:
            runner = self.setup_runner(stream)
            with self.assertRaises(error):
                runner.call("Revise", input="x", instruction="y")
            self.assertEqual(self.client.closed, 1)
            self.assertEqual(len(self.client.calls), 1)

    def test_reject_bad_return_type(self):
        bad = reply()
        bad[4]["value"]["sent"] = "fourteen"
        with self.assertRaisesRegex(ValueError, "metrics.sent"):
            self.setup_runner(bad).call("Draft", input="x")

    def test_cancel_closes_stream_without_second_stage(self):
        stop = Event()

        def cancel_stream():
            yield from reply()[:2]
            stop.set()
            yield reply()[2]
            self.fail("read beyond cancellation")

        runner = self.setup_runner(cancel_stream(), cancelled=stop.is_set)
        with self.assertRaises(CancelledError):
            runner.call("Revise", input="x", instruction="y")
        self.assertEqual(self.client.closed, 1)
        self.assertEqual(len(self.client.calls), 1)
        with self.assertRaises(CancelledError):
            runner.call("Draft", input="x")
        self.assertEqual(len(self.client.calls), 1)

    def test_cancel_after_completion_prevents_next_request(self):
        stop = Event()

        def cancel_after_draft():
            yield from reply()
            stop.set()

        runner = self.setup_runner(cancel_after_draft(), cancelled=stop.is_set)
        with self.assertRaises(CancelledError):
            runner.call("Revise", input="x", instruction="y")
        self.assertEqual(len(self.client.calls), 1)

    def test_sdk_retries_empty_response_and_preserves_invocation_boundaries(self):
        client = Client("http://127.0.0.1", "fixture")
        runner = Functions(client, self.document, {"DraftCode": "DraftCode@7", "ReviewCode": "ReviewCode@8"})
        draft = [dict(event, id="a", seq=i) for i, event in enumerate(reply())]
        review = [dict(event, id="b", seq=i) for i, event in enumerate(reply(review=True))]
        responses = [wire([]), wire(draft), wire(review)]
        with patch("infer.HTTPConnection") as connection:
            http = connection.return_value
            http.getresponse.side_effect = responses
            result = runner.call("Revise", input="x", instruction="y")
            self.assertEqual(result["metrics"]["path"], 2)
            self.assertEqual(http.close.call_count, 3)
            self.assertTrue(all(r.closed for r in responses))
            requests = [json.loads(c.args[2]) for c in http.request.call_args_list]
            self.assertEqual(requests[0], requests[1])
            self.assertEqual(requests[2]["mode"], "ReviewCode@8")
            self.assertEqual(requests[2]["messages"][1]["content"], "café — 東京")

        for events, error in [(draft[:1], TransportError),
                              (draft[:1] + review[1:], ValueError),
                              (draft[:1] + draft[2:], ValueError),
                              (draft[:1] + [dict(type="inference.error", id="a", seq=1,
                                                message="incomplete")], RuntimeError)]:
            with patch("infer.HTTPConnection") as connection:
                response = wire(events)
                connection.return_value.getresponse.return_value = response
                with self.assertRaises(error):
                    runner.call("Revise", input="x", instruction="y")
                self.assertEqual(connection.call_count, 1)
                self.assertTrue(response.closed)


if __name__ == "__main__":
    unittest.main()
