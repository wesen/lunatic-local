"""Compare active expert and eight-row group counts in historical GB10 data."""
import gzip
import io
import struct
import subprocess
from collections import Counter

rev = "46f3d82cd2b28ed7eeeefd98a8303e6bd1c2ac9d"
folder = "ttmp/2026/12/14/GB10-028--reduce-qwen4-verification-time-on-dgx-spark/scripts/"

def get(name):
    return subprocess.check_output(["git", "show", rev + ":" + folder + name])

raw = io.BytesIO(gzip.decompress(get("routes.bin.gz")))
record = struct.Struct("<129I")
blocks, layers, extra = Counter(), Counter(), Counter()
for line in get("04-routes.txt").decode().splitlines():
    if not line.startswith("TRACE "):
        continue
    width = int(line.split()[2])
    blocks[width] += 1
    for _ in range(40):
        recorded, *ids = record.unpack(raw.read(record.size))
        hits = Counter(ids[:8 * width])
        groups = sum((n + 7) // 8 for n in hits.values())
        assert recorded == groups
        layers[width] += groups != len(hits)
        extra[width] += groups - len(hits)
assert not raw.read()
print("width blocks layers_with_difference extra_groups")
for w in sorted(blocks):
    print(w, blocks[w], layers[w], extra[w])
