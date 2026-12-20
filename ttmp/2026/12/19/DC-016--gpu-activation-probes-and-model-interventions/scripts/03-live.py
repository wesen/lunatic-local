"""Run with DC-015 live15.py on an isolated server with the 02-operator-example.py policy."""
import json
import live15

live15.SOCKET = "private/operator16.sock"
ctl = live15.ctl
assert not ctl("list")


def generate(arm):
    # Keep the prompt fixed. The unprofiled request can change its output.
    with live15.request(None, max_tokens=8) as response:
        answer = json.load(response)
    usage = answer["usage"]
    hit = usage["prompt_tokens_details"]["cached_tokens"]
    content = answer["choices"][0]["message"]["content"]
    print(arm, "cached", hit, "of", usage["prompt_tokens"], "completion", usage["completion_tokens"])
    return hit, content


_, baseline = generate("disabled")
try:
    for arm in ("read", "zero", "steer"):
        ctl("attach" if arm == "read" else "replace", "block", "private16/"+arm+".json")
        hit, content = generate(arm)
        page = ctl("drain", "block")
        assert not page["lost"] and page["events"]
        records = [e["values"] for e in page["events"]]
        assert all(r[-1] == page["revision"] and r[7] == 0 for r in records)
        assert {r[2] for r in records} == ({0} if arm == "read" else {0, 1})
        assert (hit > 0) == (arm == "read")
        if arm != "steer":
            assert content == baseline
        print("revision", page["revision"], "records", len(records), "changed", content != baseline)
finally:
    ctl("detach", "block")
hit, restored = generate("restored")
assert hit == 0 and restored == baseline
assert not ctl("list")
print("PASS")
