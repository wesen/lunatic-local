"""Reuse the GB10-016 ABBA reducer. Verify the timed request order, output counts and templates."""
import gzip
import hashlib
import json
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile

d = Path(__file__).resolve().parent
previous = d.parents[1] / "GB10-016--routed-qwen3-6-experts-on-the-gb10-cuda-path" / "scripts"
decoder = json.JSONDecoder()

def reduce(family, data, temporary):
    paths = temporary / (family + ".txt")
    paths.write_text(data)
    blocks = data.split("\nTRIAL ")[1:]
    assert len(blocks) == 4
    timed = {}
    for block, arm in zip(blocks, ("a1", "b1", "b2", "a2")):
        mode = "plain" if arm[0] == "a" else "llama"
        assert block.startswith(f"{arm} {mode}\n")
        assert f"\nRUN {family} {mode} 8192 1 single\n" in block
        replies = [decoder.raw_decode(line.split("REPLY ", 1)[1])[0]
                   for line in block.splitlines() if "REPLY {" in line]
        assert len(replies) == 11
        assert [r["name"] for r in replies[:2]] == ["canary", "warmup"]
        timed[arm] = replies[2:]
        assert len({(r["name"], r["rep"]) for r in timed[arm]}) == 9
        u = [r["usage"] for r in timed[arm]]
        print("PROMPTS", family, arm, [x["prompt_tokens"] for x in u], "cached",
              [x.get("prompt_tokens_details", {}).get("cached_tokens") for x in u])
    for group in zip(*timed.values()):
        assert len({(r["name"], r["rep"], r["history_sha256"], r["limit"]) for r in group}) == 1
        assert all(r["limit"] == 128 and r["stream"] for r in group)
    for x, y in (("a1", "a2"), ("b1", "b2"), ("a1", "b1"), ("a2", "b2")):
        pairs = list(zip(timed[x], timed[y]))
        print("AGREEMENT", family, x, y,
              "prompt_lengths", sum(a["usage"]["prompt_tokens"] == b["usage"]["prompt_tokens"] for a, b in pairs),
              "output_digests", sum(a["digest"] == b["digest"] for a, b in pairs), "of", len(pairs))
    print(subprocess.check_output([sys.executable, previous / "15-compare.py", paths], text=True), end="")
    speeds = []
    for engine in ("a", "b"):
        rows = timed[engine+"1"] + timed[engine+"2"]
        speeds.append(median(r["tps"] for r in rows))
    print("SUMMARY", family, "native", speeds[0], "llama", speeds[1], "relative_pct", 100*(speeds[0]/speeds[1]-1))

if __name__ == "__main__":
    path = Path(sys.argv[1])
    raw = gzip.decompress(path.read_bytes()) if path.suffix == ".gz" else path.read_bytes()
    print("SOURCE", path.name, hashlib.sha256(raw).hexdigest())
    text = raw.decode()
    (d / ".external").mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(dir=d / ".external") as tmp:
        if path.name == "14-paired.txt":
            reduce("moe", text, Path(tmp))
        else:
            sections = text.split("\nBEGINMODEL ")[1:]
            assert len(sections) == 3
            for family, body in zip(("dense", "moe", "flint"), sections):
                assert body.startswith(family + "\n")
                assert body.count("\nENDMODEL " + family + "\n") == 1
                reduce(family, body, Path(tmp))
