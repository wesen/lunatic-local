#!/bin/bash
# Reuse the six verified public overlays, private IPC, offline container, and exact target flags.
set -euo pipefail
mode=$1
id=$2
here=$(realpath "$(dirname "$0")")
# scripts -> ticket -> day -> month
old=$here/../../../13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts
echo "ed2ab9699cece6632b0a98dbca99c5d895713c34f9a38ede713a8ba32fb74cbf  $old/03-vllm.sh" | sha256sum -c -
test "$mode" = ordinary || test "$mode" = spec
[[ "$id" =~ ^[a-z0-9-]+$ ]]
launcher="$here/replay-$id.sh"
python3 - "$old/03-vllm.sh" "$launcher" "$mode" <<'PY'
import sys
from pathlib import Path
src,dst,mode=sys.argv[1:]
s=Path(src).read_text()
s=s[:s.index('docker exec "$server" python3 -u /bench/03-client.py')]
def once(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
once('sx=$here/sources/sxuff','''origin=$here/../../../13/GB10-009--matched-spark-requests-and-independent-vllm-control/scripts
sx=$origin/sources/sxuff''')
i=s.index("client4=")
j=s.index("image=",i)
s=s[:i]+s[j:]
i=s.index('test -f "$client4')
j=s.index('echo "8fade4ca',i)
s=s[:i]+'''mkdir -p "$here/runs"
bench="$here/runs/$run"
mkdir "$bench"
cp "$here/02-client.py" "$here/00-fixed.json" "$bench/"
sha256sum "$bench"/*
'''+s[j:]
once('gb10-009-$run','gb10-045-$run')
s=s.replace('"$root/$run-server.log"','"$bench/server.log"')
if mode=="ordinary":
    i=s.index(' \\\n    --speculative-config ')
    j=s.index("')\n",i)
    s=s[:i]+s[j+1:]
assert ("--speculative-config" in s)==(mode=="spec")
assert 'trap cleanup_gb9 EXIT' in s
s+='docker exec "$server" python3 -u /bench/02-client.py '+mode+'\n'
Path(dst).write_text(s)
PY
bash -n "$launcher"
sha256sum "$launcher"
if test "${3:-run}" != check; then bash "$launcher" "$id"; fi
