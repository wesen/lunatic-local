"""Compare archived native decisions against a menu over ready widths."""
import json
import struct
from collections import Counter
from pathlib import Path

def f32(x):
    return struct.unpack("<f", struct.pack("<f", x))[0]

log, = Path("ttmp/2026/12/19").glob("DC-002*/scripts/compiled.log")
totals = Counter()
for line in log.read_text().splitlines():
    if not line.startswith("TRACE "):
        continue
    for r in json.loads(line[6:])["rounds"]:
        if r["forced"]:
            totals["injected"] += 1
            continue
        legal = [w for w in (4, 8, 12, 16) if w <= r["available"]]
        choice = max(legal)
        if choice == 8 and f32(r["ema"]) < f32(2.15):
            choice = 4
        pos = r["position"]
        # The recorded Qwen4 fixture enters long context at 2048.
        actual = min(choice, 2048 - pos) if pos < 2048 else choice
        assert (choice, actual, pos < 2048) == (
            r["requested"], r["width"], r["short_ctx"])
        totals["matched"] += 1
        totals["clamped"] += choice != actual
        totals["always_eight_differs"] += choice != 8
print(dict(totals))
