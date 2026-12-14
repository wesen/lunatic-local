#!/bin/bash
# Read only the public directory tree at the pinned revision.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p sources
rev=8a4ed98b6b6d8e493adb569640194b4a36c5c4a2
url="https://api.github.com/repos/sxuff/inkling-2-mini-spark/git/trees/$rev?recursive=1"
echo "$url"
curl -fsSL --retry 2 "$url" -o sources/sx-tree.json
python3 - "$rev" <<'PY'
import sys,json
from pathlib import Path
records=json.loads(Path("sources/sx-tree.json").read_text())
assert records["sha"]==sys.argv[1] and not records["truncated"]
for entry in records["tree"]:
    p=entry["path"]
    if entry["type"]=="blob" and p.startswith(("results/dflash2/","results/ab/","scripts/","overlay/")):
        print(entry["sha"],entry["size"],p)
PY
