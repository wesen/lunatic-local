#!/bin/bash
set -euo pipefail
date -u
grep -E '^(MemTotal|MemFree|MemAvailable|Cached|SReclaimable|SwapFree):' /proc/meminfo
python3 - <<'PY'
from pathlib import Path
from platform import release
print("kernel", release())
base = Path("/sys/fs/cgroup")
for line in Path("/proc/self/cgroup").read_text().splitlines():
    if not line.startswith("0::/"): continue
    d=base / line[4:]
    assert d.is_relative_to(base)
    depth=0
    while d.is_relative_to(base):
        print("CGROUP",depth,[(k,(d/k).read_text().strip()) for k in ("memory.max","memory.current") if (d/k).is_file()])
        d=d.parent
        depth+=1
PY
date -u
