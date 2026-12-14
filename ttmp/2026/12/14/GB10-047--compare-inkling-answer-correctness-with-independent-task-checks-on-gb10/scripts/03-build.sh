#!/bin/bash
# Use the existing perf_inkling CLI, scope the fixed-input branch to the disposable binary.
set -euo pipefail
date -u
d=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
src=crates/cli/src/bin/perf_inkling.rs
test ! -e "$src.47"
cp "$src" "$src.47"
trap 'mv "$src.47" "$src"; touch "$src"' EXIT
sha256sum "$src" crates/cuda/src/{runner,engine,weights}.rs "$d"/{00-input.json,03-native.rs}
python3 - "$src" "$d" <<'PY'
from pathlib import Path
import sys,json,hashlib
p,d=map(Path,sys.argv[1:])
b=(d/"00-input.json").read_bytes()
assert hashlib.sha256(b).hexdigest()=="7b8deca0bd7bed89ae8f1624b77063c19747fd788594d1bb472f8ff6e3995133"
t=json.loads(b)
assert all(x["prompt"].isascii() and set(x)=={"prompt","limit","key"} for x in t)
raw="&["+",\n".join("("+json.dumps(q["key"])+","+json.dumps(q["prompt"])+","+str(q["limit"])+")" for q in t)+"]"
code=(d/"03-native.rs").read_text().replace("INPUT_ROWS",raw)
s=p.read_text()
mark="    if let Some(pf) = ppl_path {"
assert s.count(mark)==2
p.write_text(s.replace(mark,code+"\n"+mark,1))
PY
sha256sum "$src"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build --locked -p lunatic-local --no-default-features --features cuda --bin perf_inkling
sha256sum target/debug/perf_inkling
date -u
