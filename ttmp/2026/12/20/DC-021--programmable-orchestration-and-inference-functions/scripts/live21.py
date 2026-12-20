"""Run the compiled review.inference fixture on a dedicated loopback server.

Copy infer.py and inference_functions.py beside this script. Use the public
test server credential only. The report excludes credentials and prompts.
"""
import argparse
from contextlib import closing
import hashlib
import json
from pathlib import Path

from infer import Client
from inference_functions import Functions


class RecordingClient(Client):
    def infer(self, **params):
        events = []
        self.calls.append((params, events))
        with closing(super().infer(**params)) as stream:
            for event in stream:
                events.append(event)
                yield event


def verify(client, index, expected_mode, tag, result, prefix=""):
    request, events = client.calls[index]
    first = events[0]
    assert first["type"] == "inference.start"
    assert first["mode"]["ref"] == request["mode"] == expected_mode
    text = "".join(e["text"] for e in events if e["type"] == "text.delta")
    assert text and result["original" if prefix else "text"] == text
    retained = client.invocation(first["id"])
    assert retained["id"] == first["id"]
    metrics = result[prefix + "metrics"]
    saved, = retained["results"]
    assert metrics == saved["value"] and metrics["path"] == tag
    usage = result[prefix + "usage"]
    assert usage == retained["complete"]["usage"]
    assert metrics["sent"] == usage["completion_tokens"] > 0
    print(json.dumps(dict(call=index, mode=expected_mode, id=first["id"],
                          program=saved["program"], metrics=metrics, usage=usage,
                          sha256=hashlib.sha256(text.encode()).hexdigest())))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base_url")
    parser.add_argument("fixture_token")
    parser.add_argument("document", type=Path)
    args = parser.parse_args()
    document = json.loads(args.document.read_text())
    client = RecordingClient(args.base_url, args.fixture_token)
    client.calls = []
    pins = client.install(document)
    runner = Functions(client, document, pins)
    prompt = "Write a Rust function returning the square of an i32."
    instruction = "Return the corrected Rust implementation without commentary."
    single = runner.call("Draft", input=prompt)
    verify(client, 0, pins["DraftCode"], 1, single)
    pair = runner.call("Revise", input=prompt, instruction=instruction)
    assert len(client.calls) == 3
    assert len({events[0]["id"] for _, events in client.calls}) == 3
    verify(client, 1, pins["DraftCode"], 1, pair, "original_")
    review = pair["original_metrics"]["accepted"] > 0
    expected = "ReviewCode" if review else "DraftCode"
    verify(client, 2, pins[expected], 2 if review else 1, pair)
    assert client.calls[2][0]["messages"] == [
        dict(role="system", content=instruction), dict(role="user", content=pair["original"])]
    print("PASS single and conditional pair, reviewed using", expected)


if __name__ == "__main__":
    main()
