#!/bin/bash
# One short API check during the CPU-only release link. Retain full fixed-history work for the queued job.
set -euo pipefail
test ! -e gb36-paired.rc
test "$(grep -c '^    Finished .*release' gb36-paired.log)" = 1
grep -qx 'BUILD pair' gb36-paired.log
here=$(realpath "$(dirname "$0")")
mode=${1:-ordinary}
id=gb45-pilot
if test "$mode" = spec;then id=gb45-draft;fi
bash "$here/02-serve.sh" "$mode" "$id" check
python3 - "$here" "$id" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
client=(p/"02-client.py").read_text()
end=client.index("            for k,d in rows.items():live")
(p/"pilot.py").write_text(client[:end]+'    emit("PILOT_END",mode)\n')
sh=p/("replay-"+sys.argv[2]+".sh")
s=sh.read_text()
assert s.count("02-client.py")==2
sh.write_text(s.replace("02-client.py","pilot.py"))
PY
sha256sum "$here/pilot.py" "$here/replay-$id.sh"
bash "$here/replay-$id.sh" "$id"
