"""Reduce the three arms against identical output and schedule, then test DC-010's E4 goal."""
import gzip
import json
import sys
from collections import defaultdict
from pathlib import Path
from statistics import median
from math import ceil


def records(path, prefix=b"GAPS "):
    with gzip.open(path) as f:
        for line in f:
            assert line.startswith(prefix)
            yield json.loads(line[len(prefix):])


def key(r):
    return r["case"], r["policy"]


def signature(r):
    fields = "position requested width short_ctx matched produced retained_inputs delivered anchor next_position".split()
    return r["prompt"], r["tokens"], [[x[k] for k in fields] for x in r["rounds"]]


def verify(r, direct):
    pos, count = len(r["prompt"]), 1
    assert r["cached"] == (0 if r["phase"] == "cold" else pos)
    assert len(r["at_ns"]) == len(r["tokens"])
    assert r["decode_ns"] == r["ns"] - r["at_ns"][0]
    assert r["timing"] is None or len(r["timing"]) == len(r["rounds"])
    for x in r["rounds"]:
        assert x["position"] == pos
        assert 0 < x["delivered"] <= x["produced"] <= x["width"]
        assert x["matched"] + 1 == x["produced"] == x["retained_inputs"]
        if r["policy"] == "Fixed(4)":
            assert x["requested"] == 4
        count += x["delivered"]
        pos += x["produced"]
        assert pos == x["next_position"]
        if x["delivered"] == x["produced"]:
            assert r["tokens"][count-1] == x["anchor"]
        else:
            assert count == len(r["tokens"])
        assert x["graph"] != direct
    assert count == len(r["tokens"]) == (2 if r["phase"] == "cancel" else 64)
    if r["phase"] in ("forward", "reverse"):
        assert all(t["dispatch"] == ("direct" if direct else "replay") for t in r["timing"] or [])


def main(folder):
    arms = {arm: list(records(folder / (arm + ".gz"))) for arm in ("graph", "direct", "profile")}
    trace = defaultdict(list)
    for x in records(folder / "intervals.gz", b""):
        group = trace[x["generation"]]
        assert x["seq"] == len(group) and 0 <= x["busy"] <= x["start"] - x["ready"]
        assert x["end"] >= x["start"] and (not group or group[-1]["end"] == x["ready"])
        group.append(x)
    seen, phases, cold, cancel = {}, defaultdict(list), {}, {}
    for i, (a, b, c) in enumerate(zip(*arms.values(), strict=True), 1):
        k = key(a)
        assert i == a["generation"] == b["generation"] == c["generation"]
        assert k == key(b) == key(c) and a["phase"] == b["phase"] == c["phase"]
        assert len(trace[i]) == len(c["rounds"])
        phases[k].append((a["phase"], bool(a["timing"])))
        for r in (a, b, c):
            verify(r, r is b)
            assert bool(r["timing"]) == bool(a["timing"])
            assert signature(r) == signature(a), (i, k, "arms differ")
        if a["phase"] == "cold":
            cold[k] = signature(a)
        if a["phase"] in ("forward", "reverse"):
            assert signature(a) == seen.setdefault(k, signature(a)), (i, k, "warm repeats differ")
        if a["phase"] == "cancel":
            assert a["tokens"] == seen[k][1][:2]
            cancel[k] = a["rounds"][0]["produced"] - 1
    assert len(trace) == len(arms["graph"])
    assert all(p == [("cold", True), ("prime", True), ("forward", False), ("forward", True),
                     ("reverse", True), ("reverse", False), ("cancel", True)] for p in phases.values())
    panel = next(Path(__file__).resolve().parents[5].glob("2026/12/19/DC-011*/scripts/schedule.json"))
    ids = [str(x["test"]) for x in json.loads(panel.read_text())["families"]]
    assert set(seen) == {(q, p) for q in ids for p in ("Native", "Fixed(4)")}
    assert all(seen[q, "Native"][0] == seen[q, "Fixed(4)"][0] for q in ids)
    print("verified generations per arm", len(trace), "schedules", len(seen),
          "cold equals warm schedules", sum(cold[k] == seen[k] for k in seen),
          "cancelled undelivered", sum(cancel.values()))
    print("equal warm output IDs across width policies", sum(seen[q,"Native"][1] == seen[q,"Fixed(4)"][1] for q in ids))
    for policy in ("Native", "Fixed(4)"):
        def warm(arm):
            return [r for r in arms[arm] if r["policy"] == policy and r["phase"] in ("forward", "reverse")]
        for arm in arms:
            for marked in (False, True):
                rows = [r for r in warm(arm) if bool(r["timing"]) == marked]
                gaps = sorted(b - a for r in rows for a,b in zip(r["at_ns"], r["at_ns"][1:]))
                print(policy, arm, "marked", marked, "tokens/s", round(1e9*len(gaps)/sum(r["decode_ns"] for r in rows),3),
                      "first_ms_p50", round(median(r["at_ns"][0] for r in rows)/1e6,3),
                      "callback_ms_p95", round(gaps[ceil(.95*len(gaps))-1]/1e6,3))
        largest, smallest = defaultdict(int), {}
        pairs = charge = total = every = rounds = equal = 0
        for r in warm("profile"):
            xs = trace[r["generation"]]
            gaps = [x["start"] - x["ready"] for x in xs]
            rounds += len(xs)
            pairs += len(xs)//2
            rs = r["rounds"]
            equal += sum(a["width"] == b["width"] for a,b in zip(rs[::2],rs[1::2]))
            total += r["decode_ns"]
            charge += sum(gaps[1::2])
            every += sum(gaps)
            largest[key(r)] = max(largest[key(r)], sum(gaps))
        for r in warm("graph"):
            k = key(r)
            if r["timing"]:
                largest[k] = max(largest[k], sum(x["before_gpu_us"]*1000 for x in r["timing"]))
            else:
                smallest[k] = min(smallest.get(k,r["decode_ns"]), r["decode_ns"])
        # A sensitivity check favorable even to removing *every* launch gap.
        worst, qid = max((largest[k]/smallest[k], k[0]) for k in smallest)
        assert 0 <= charge <= every < total
        print(policy, "graphs", rounds, "pairs", pairs, "equal_width", equal, "decode_ns", total,
              "all_ns", every, "pair_ns", charge, "pair_us", round(charge/pairs/1000,3))
        print(policy, "pair_gain_pct", round(100*charge/(total-charge),6), "all_gain_pct", round(100*every/(total-every),6),
              "worst_all_fraction_pct", round(100*worst,5), "question", qid,
              "required_pct", round(100*3/103,5), "decision", "stop" if worst < 3/103 else "investigate")


if __name__ == "__main__":
    main(Path(sys.argv[1]))
