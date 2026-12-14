#!/bin/bash
# Public reference material, saved as inert text under this ticket, never imported.
set -euo pipefail
cd "$(dirname "$0")"
mkdir -p sources
date -u
base=https://huggingface.co/incoai/Inkling-2-Mini-DFlash2/raw/4f9088ea66c21f2b99ed657d1941c306b03e84d2
bench=https://raw.githubusercontent.com/sxuff/inkling-2-mini-spark/8a4ed98b6b6d8e493adb569640194b4a36c5c4a2
for item in "$base/config.json" "$base/sglang_inkling_dflash2.py" "$base/README.md" "$bench/scripts/bench.py"; do
    f=sources/$(basename "$item").txt
    echo "$item"
    curl -fsSL --retry 3 "$item" -o "$f"
    sha256sum "$f"
done
# Only extract literal prompt pairs. Never evaluate expressions or execute the reference programs.
python3 - <<'PY'
import ast
from pathlib import Path
for p in sorted(Path("sources").glob("*.py.txt")):
    print(p)
    tree=ast.parse(p.read_text())
    for n in ast.walk(tree):
        if isinstance(n,(ast.FunctionDef,ast.ClassDef)):
            print(n.lineno,n.name)
        if isinstance(n,ast.Assign) and getattr(n.targets[0],"id","")=="PROMPTS":
            cases=ast.literal_eval(n.value)
            print("prompt lengths",[(a,len(b)) for a,b in cases])
PY
