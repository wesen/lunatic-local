#!/bin/bash
# Derive the exact GB10-045 container launcher. Change only client, inputs and unique run ID.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
older=$d/../../GB10-045--diagnose-inkling-target-disagreements-on-identical-histories/scripts
# The answer test is untimed. Exclude the native replay while CPU-only work may continue.
while tmux has-session -t =gb48-draft 2>/dev/null;do sleep 1;done
mode=$1
id=$2
bash "$older/02-serve.sh" "$mode" "$id" check
launcher="$d/replay-$id.sh"
python3 - "$older/replay-$id.sh" "$launcher" <<'PY'
from pathlib import Path
import sys
src,dst=map(Path,sys.argv[1:])
s=src.read_text()
for old,new,n in [("02-client.py","04-client.py",2),("00-fixed.json","00-input.json",1),("gb10-045-","gb10-047-",1)]:
    assert s.count(old)==n,(old,s.count(old))
    s=s.replace(old,new)
assert "00-cases" not in s
dst.write_text(s)
PY
bash -n "$launcher"
sha256sum "$launcher"
if test "${3:-run}" = check; then exit 0;fi
f="$d/runs/$id.raw"
mkdir -p "$d/runs"
test ! -e "$f"
bash "$launcher" "$id" |tee "$f"
bash "$d/01-decode.sh" run <"$f"
