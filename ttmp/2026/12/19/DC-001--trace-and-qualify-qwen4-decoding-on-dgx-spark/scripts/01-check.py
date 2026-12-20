"""Check coverage and device/host accounting in perf_qwen4_cuda --qualify-rounds."""
from collections import Counter
import json
from pathlib import Path
import sys

lines = Path(sys.argv[1]).read_text().splitlines()
expected = {(sampled, w, clamp, reject, j)
            for sampled in (True, False) for w in (4, 8, 12, 16)
            for clamp in (True, False) for reject in (True, False)
            for j in range(1, (3 if clamp else w) + 1 - reject)}
modes = Counter()
gap = Counter()
assert any(line == f'QUALIFIED {len(expected)} forced cases' for line in lines)
assert sum(line.startswith("APPEND ") for line in lines) == 4
for line in lines:
    if not line.startswith("TRACE "):
        continue
    item = json.loads(line[6:])
    rows = item["rounds"]
    for row in rows:
        n = row["produced"]
        assert n == row["matched"] + 1 == row["retained_inputs"]
        assert n == row["next_position"] - row["position"]
        assert 1 <= row["delivered"] <= n <= row["width"]
        assert row["width"] <= row["requested"] <= row["available"]
        modes[row["short_ctx"], row["graph"]] += 1
    for a, b in zip(rows, rows[1:]):
        assert a["next_position"] == b["position"]
        assert a["produced"] == a["delivered"]
    if item.get("baseline"):
        continue
    r = rows[0]
    clamp = r["width"] != r["requested"]
    expected.remove((item["sampled"], r["requested"], clamp, item["mismatch"], item["j"]))
    assert item["cached"] == r["position"]
    assert r["delivered"] == item["j"]
    gap[r["produced"] - r["delivered"]] += 1
assert not expected
assert modes[True, False] and modes[True, True] and modes[False, True]
print("first rounds", sum(gap.values()), "partial", sum(gap.values())-gap[0], "largest gap", max(gap))
print("all rounds by (short, graph)", dict(modes))
