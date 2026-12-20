"""Collect one warmed, exclusive, loopback chat request via the local operator CLI."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import subprocess
import time
import urllib.request

from observatory import timeline

SCHEMA = Path("crates/inference-programs/schema.json")


class Operator:
    def __init__(self, binary, socket):
        self.command = [binary, "programs", "--socket", socket]

    def __call__(self, *args):
        return json.loads(subprocess.check_output([*self.command, *args]))


def chat(port, body):
    """Collect the client-visible gap distribution, never persisting the text."""
    payload = dict(body, stream=True, stream_options={"include_usage": True})
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                                 json.dumps(payload).encode(), {"Content-Type": "application/json"})
    start = time.perf_counter_ns()
    messages, samples = [], []
    usage = finish = None
    with urllib.request.urlopen(req, timeout=120) as response:
        for line in response:
            if not line.startswith(b"data: "):
                continue
            if line.strip() == b"data: [DONE]":
                break
            chunk = json.loads(line[6:])
            if chunk.get("usage"):
                usage = chunk["usage"]
            for choice in chunk["choices"]:
                text = choice["delta"].get("content")
                if text:
                    messages.append(text)
                    samples.append(time.perf_counter_ns())
                finish = choice.get("finish_reason") or finish
    elapsed = time.perf_counter_ns() - start
    if not usage or finish is None:
        raise ValueError("missing final chat usage or finish reason")
    digest = hashlib.sha256("".join(messages).encode()).hexdigest()
    return dict(digest=digest, tokens=usage["completion_tokens"], finish=finish,
                prompt=usage["prompt_tokens"], cached=usage.get("prompt_tokens_details", {}).get("cached_tokens", 0),
                elapsed_ns=elapsed, first_content_ns=samples[0]-start if samples else None,
                gaps_ns=[b-a for a,b in zip(samples,samples[1:])])


def capture(ctl, name, dest, manifest, run, *, live=False, continuous=True):
    """One destructive reader. The caller owns the attachment and the quiet interval."""
    initial = ctl("inspect", name)
    if initial["queued"]:
        raise ValueError("capture requires an empty initial queue")
    if "schema" not in manifest:
        manifest = dict(manifest, schema=json.loads(SCHEMA.read_text()))
    with Path(dest).open("x") as out, ThreadPoolExecutor(max_workers=1) as worker:
        records = []
        def write(kind, **data):
            record = dict(kind=kind, **data)
            out.write(json.dumps(record, separators=(",", ":"))+"\n")
            out.flush()
            records.append(record)

        def drain():
            page = ctl("drain", name)
            if page["events"]:
                write("page", **page)
                if live:
                    print(timeline(records), flush=True)
            return bool(page["events"])

        write("start", version=1, manifest=manifest, stats=initial, programs=ctl("list"))
        t0 = time.perf_counter_ns()
        task = worker.submit(run)
        while continuous and not task.done():
            drain()
        output = task.result()
        while drain():
            pass
        final = ctl("inspect", name)
        write("end", stats=final, programs=ctl("list"), output=output,
              collected_ns=time.perf_counter_ns()-t0)
        if live:
            print(timeline(records))
        return records


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", default="./lunatic-local")
    parser.add_argument("--socket", required=True)
    parser.add_argument("--name", default="trace")
    parser.add_argument("--port", type=int, required=True)
    parser.add_argument("--manifest", type=Path, required=True)
    parser.add_argument("--body", type=Path, required=True)
    parser.add_argument("--live", action="store_true")
    parser.add_argument("output")
    args = parser.parse_args()
    manifest = json.loads(args.manifest.read_text())
    for key in ("model", "draft", "workload", "policy"):
        if key not in manifest:
            parser.error(f"missing manifest {key}")
    body = json.loads(args.body.read_text())
    ctl = Operator(args.binary, args.socket)
    capture(ctl, args.name, args.output, manifest, lambda: chat(args.port, body), live=args.live)


if __name__ == "__main__":
    main()
