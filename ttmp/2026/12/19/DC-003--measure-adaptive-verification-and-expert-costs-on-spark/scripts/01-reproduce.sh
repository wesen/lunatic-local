#!/bin/bash
# Run from checkout root. Inputs are pinned in the Tulip research history.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
rev=46f3d82cd2b28ed7eeeefd98a8303e6bd1c2ac9d
work=$(mktemp -d)
git archive "$rev" 'ttmp/2026/12/14/GB10-028*/scripts/*' 'ttmp/2026/12/14/GB10-034*/scripts/*' 'ttmp/2026/12/14/GB10-041*/scripts/*' | tar -xf - -C "$work"
(cd "$work" && python3 "$d/03-screen.py")
python3 "$d/00-fit.py" "$work"/ttmp/2026/12/14/GB10-028*/scripts > "$work/routes.json"
python3 - "$work/routes.json" <<'PY'
import json,sys,struct
a=json.load(open(sys.argv[1]))
b=json.load(open("tools/decoding-compiler/routes.json"))
assert a.keys()==b.keys()
for k in a:
    assert struct.pack('<f',a[k])==struct.pack('<f',b[k])
print('routes.json reproduces the FP32 constants')
PY
node tools/decoding-compiler/compile.mjs --check
python3 "$d/02-report.py" "$d/dc3-warm.log"
