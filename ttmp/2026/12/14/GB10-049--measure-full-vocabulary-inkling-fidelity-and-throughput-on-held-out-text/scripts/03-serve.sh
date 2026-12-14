#!/bin/bash
# Derive the exact ordinary vLLM launcher and HTTP query from GB10-045.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
old=$(realpath "$here"/../../GB10-045--*/scripts)
id=$1
bash "$old/02-serve.sh" ordinary "$id" check
python3 - "$here" "$old" "$id" <<'PY'
from pathlib import Path
import sys
d,old=map(Path,sys.argv[1:3])
fn="replay-"+sys.argv[3]+".sh"
s=(old/fn).read_text()
for a,b,n in [("02-client.py","03-client.py",2),("00-fixed.json","00-ids.json",1),("gb10-045-","gb10-049-",1)]:
    assert s.count(a)==n,a
    s=s.replace(a,b)
(d/fn).write_text(s)
c=(old/"02-client.py").read_text().split("def probe():")[0]
assert c.count("00-fixed.json")==1 and "def emit(" in c
(d/"03-client.py").write_text(c.replace("00-fixed.json","00-ids.json")+(d/"03-top.py").read_text())
compile((d/"03-client.py").read_text(),"03-client.py","exec")
PY
bash -n "$here/replay-$id.sh"
sha256sum "$here/replay-$id.sh" "$here/03-client.py" "$here/00-ids.json"
if test "${2:-run}" != check;then bash "$here/replay-$id.sh" "$id";fi
