"""Reconcile the expert burst experiment. Run beside captures/ on this machine."""
import json
from pathlib import Path
from statistics import mean

directory = Path(__file__).with_name("captures")

def read(name):
    return [json.loads(line) for line in (directory / name).read_text().splitlines()]

panel = read("overhead.jsonl")
assert len({(r["digest"], r["tokens"], r["cached"]) for r in panel}) == 1
for i, row in enumerate(panel):
    if row["mode"] == "off":
        continue
    start, *pages, end = read(f"{row['mode']}-{i}.jsonl")
    first, final = start["stats"], end["stats"]
    assert first["revision"] == final["revision"] and not first["queued"]
    assert all(page["revision"] == first["revision"] for page in pages)
    events = [e for page in pages for e in page["events"]]
    assert len(events) == row["drained"]
    assert final["lost"] - first["lost"] == row["lost"]
    assert final["generated"] - first["generated"] == len(events) + row["lost"] + final["queued"]
    assert final["execution_ns"] - first["execution_ns"] == row["observer_ns"]
    assert end["output"]["digest"] == row["digest"]
    # expert-flood.ts emits layer, expert, hits and groups only.
    assert all(e["hook"] == "expert_dispatch" and len(e["values"]) == 4 for e in events)

print("mode   mean request ms   mean client-gap p95 ms   mean interpreter ms   lost per request")
for mode in ("off", "count", "saturated", "continuous"):
    rows = [r for r in panel if r["mode"] == mode]
    print(mode, *(round(mean(r.get(field, 0) for r in rows) / 1e6, 4)
                  for field in ("elapsed_ns", "client_gap_p95_ns", "observer_ns")),
          [r.get("lost",0) for r in rows])
