#!/bin/bash
# Reuse the mask parser and CLI insertion point of GB10-045, for this ticket's file writer.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
tree=$(realpath "$1")
s45=$(realpath "$here"/../../GB10-045--*/scripts)
stage=$here/.external
mkdir -p "$stage"
test -f "$tree/.probe-root"
date -u
sha256sum "$here/00-ids.json" "$here/02-write.rs" "$s45/01-build.sh"
python3 - "$here" "$stage" <<'PY'
import json,sys,hashlib
from pathlib import Path
src,dst=map(Path,sys.argv[1:])
s=(src/"00-ids.json").read_bytes()
assert hashlib.sha256(s).hexdigest()=="7fdf278edca5fbd30ce6e5e230d6c1fa3c53418492b24a42541fd658c8d127d9"
w=json.loads(s)
assert list(w)==["prose","code","tool"]
assert all(len(ids)==512 and max(ids)<200000 for ids in w.values())
(dst/"00-ids.rs").write_text("&["+ ",".join("("+json.dumps(k)+",&"+json.dumps(z)+")" for k,z in w.items())+"]\n")
PY
cp "$s45/01-build.sh" "$stage/"
cp "$here/02-write.rs" "$stage/01-forced.rs"
files=(crates/cuda/cu/inkling2_attn.cu crates/cuda/cu/inkling2_norm_res.cu crates/cuda/cu/inkling2_common.cuh)
cd "$tree"
for f in "${files[@]}";do test ! -e "$f.49";cp "$f" "$f.49";done
restore(){
    for f in "${files[@]}";do mv "$f.49" "$f";touch "$f";done
}
trap restore EXIT
for mode in original clipped;do
    for f in "${files[@]}";do
        if test "$mode" = original; then cp "$stage/pre/$f" "$f";else cp "$f.49" "$f";fi
    done
    echo BUILD "$mode"
    sha256sum "${files[@]}"
    bash "$stage/01-build.sh" "$tree"
    cp target/debug/perf_inkling "$stage/$mode"
done
date -u
