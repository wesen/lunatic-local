#!/bin/bash
# Build isolated failing and corrected executables before running on the GPU.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
test ! -e "$here/$2"
date -u
sha256sum crates/cuda/src/{engine,runner,qwen35}.rs crates/cuda/tests/{tp2_qwen35_parity.rs,qsc_parity.rs,common/mod.rs} crates/serve/src/lib.rs
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo test --locked -p cuda --features cuda --test tp2_qwen35_parity --test qsc_parity --no-run --message-format=json | python3 -c '
import json,sys,shutil,pathlib
d=pathlib.Path(sys.argv[1]); d.mkdir()
seen=set()
for s in sys.stdin:
    r=json.loads(s)
    if r["reason"]=="compiler-message":
        print(r["message"]["rendered"])
    if r["reason"]=="compiler-artifact" and r.get("executable"):
        name=r["target"]["name"]; seen.add(name)
        shutil.copy2(r["executable"],d/name)
assert seen=={"tp2_qwen35_parity","qsc_parity"},seen
' "$here/$2"
sha256sum "$here/$2"/*
"$here/$2/tp2_qwen35_parity" --list
date -u
