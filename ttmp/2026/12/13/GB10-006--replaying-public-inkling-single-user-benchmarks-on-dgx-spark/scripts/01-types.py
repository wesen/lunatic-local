#!/usr/bin/env python3
"""Stream the pinned c1 prompts. Only the prompt strings are read. No upstream code runs."""
import ast
import hashlib
import json
import statistics
import sys
import time
import urllib.request
from pathlib import Path


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


def prompts():
    source = (Path(__file__).parent / "sources/bench_inkling.py.txt").read_bytes()
    assert hashlib.sha256(source).hexdigest() == "28d851adc27b96b20fccb2d8b94cd7fde7a2852ef9aab10483509cbd0c64c8b9"
    values = {}
    items = []

    def string(node):
        if isinstance(node, ast.Name):
            return values[node.id]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.Add):
            return string(node.left) + string(node.right)
        assert isinstance(node, ast.Constant) and isinstance(node.value, str), ast.dump(node)
        return node.value

    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign):
            name = getattr(node.targets[0], "id", "")
            if name in {"DOC_A", "DOC_B", "JS", "HS", "SUF"}:
                values[name] = string(node.value)
            if name == "CATS":
                cats = ast.literal_eval(node.value)
        if isinstance(node, ast.AugAssign) and getattr(node.target, "id", "") == "P":
            for item in node.value.elts:
                items.append(tuple(string(field) for field in item.elts[:3]))
    assert len(set(i[0] for i in items)) == len(items) == 40
    assert [row[1] for row in items] == [cat for cat in cats for _ in range(5)]
    return items


def stream(port, pid, category, prompt, limit):
    flags = dict(reasoning_effort="none", enable_thinking=False)
    payload = dict(model="default", messages=[dict(role="user", content=prompt)],
                   temperature=0, max_tokens=limit, stream=True,
                   stream_options=dict(include_usage=True), chat_template_kwargs=flags)
    req = urllib.request.Request(f"http://127.0.0.1:{port}/v1/chat/completions",
                                 data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
    times, reason, answer = [], [], []
    first_answer = finish = usage = None
    done = False
    start = time.monotonic_ns()
    with urllib.request.urlopen(req, timeout=1800) as resp:
        for line in resp:
            if not line.startswith(b"data:"):
                continue
            data = line[5:].strip()
            if data == b"[DONE]":
                done = True
                break
            msg = json.loads(data)
            usage = msg.get("usage") or usage
            for item in msg.get("choices", []):
                d = item.get("delta", {})
                c = d.get("content") or ""
                r = d.get("reasoning") or d.get("reasoning_content") or ""
                if c or r:
                    times.append(time.monotonic_ns() - start)
                    if c and first_answer is None:
                        first_answer = times[-1]
                    answer.append(c)
                    reason.append(r)
                finish = item.get("finish_reason") or finish
    end = time.monotonic_ns() - start
    assert done and usage and times, (pid, finish, usage, len(times))
    count = usage["completion_tokens"]
    assert 1 < count <= limit
    out = "".join(reason) + "\0" + "".join(answer)
    tps = (count - 1) * 1e9 / (end - times[0])
    row = dict(id=pid, category=category, limit=limit, prompt_sha=sha(prompt), digest=sha(out),
               usage=usage, finish=finish, reasoning_chars=sum(map(len, reason)), answer_chars=sum(map(len, answer)),
               end_ns=end, first_answer_ns=first_answer, tps=tps, published_rounding=round(tps, 1), times_ns=times)
    print("C1", json.dumps(row, separators=(",", ":")), flush=True)
    return row


def main():
    items = prompts()
    if len(sys.argv) == 1:
        for name, cat, prompt in items:
            print(name, cat, len(prompt), sha(prompt))
        return
    port = int(sys.argv[1])
    for i in range(2):
        stream(port, f"warm{i}", "warmup", "Say hello in five words.", 16)
    groups = {}
    for name, cat, prompt in items:
        row = stream(port, name, cat, prompt, 1024)
        groups.setdefault(cat, []).append(row["published_rounding"])
    med = {k: statistics.median(samples) for k, samples in groups.items()}
    print("C1_MEDIANS", json.dumps(med), flush=True)
    print("C1_MEAN", statistics.mean(med.values()), flush=True)


if __name__ == "__main__":
    main()
