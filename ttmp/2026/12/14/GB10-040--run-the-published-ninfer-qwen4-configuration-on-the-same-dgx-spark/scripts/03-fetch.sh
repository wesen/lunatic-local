#!/bin/bash
# Use GB10-011's hash validator, free-space check, and resumable curl transfer.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
reader=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/02-fetch.py
sha256sum "$reader" "$here/sources/ninfer.json"
df -B1 .
python3 -u - "$reader" "$here" <<'PY'
import runpy,sys
from pathlib import Path
api=runpy.run_path(sys.argv[1])
fetch=api["fetch"]
fetch.__globals__["here"]=Path(sys.argv[2])
api["wanted"]["ninfer"]=["qwen4_35b_a3b.ninfer"]
fetch("ninfer",False)
PY
df -B1 .
date -u
