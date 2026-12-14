#!/bin/bash
# Compare builds that differ only at the Inco dispatch. Output instrumentation runs after timing.
set -euo pipefail
tree=$(realpath "$1")
here=$(realpath "$(dirname "$0")")
test -f "$tree/.probe-root"
cd "$tree"
p=crates/cuda/src/qwen4_dflash2.rs
cli=crates/cli/src/bin/perf_inkling.rs
test ! -e "$p.36"
test ! -e "$cli.36"
cp "$p" "$p.36"
cp "$cli" "$cli.36"
trap 'mv "$p.36" "$p"; mv "$cli.36" "$cli"; touch "$p" "$cli"' EXIT
date -u
sha256sum "$p" "$cli" crates/cuda/cu/qwen4_dflash2.cu
python3 "ttmp/2026/12/13/GB10-012--inkling-prefill-and-long-context-release-checks/scripts/00-record.py"
python3 - "$p" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
lines=p.read_text().splitlines(True)
keys=[x for x in lines if '"q4_df2_attn_ring_g4"' in x]
assert len(keys)==1 and "(Sm::Sm121a, 32, 8, 128, 2048, 0)" in keys[0]
print("OMIT",keys[0].strip())
p.write_text("".join(x for x in lines if x!=keys[0]))
PY
for arm in serial pair;do
    if test "$arm" = pair;then cp "$p.36" "$p";fi
    echo "BUILD $arm"
    sha256sum "$p" "$cli"
    time /home/manuel/.cargo/bin/cargo build --release --locked -p lunatic-local \
        --no-default-features --features cuda --bin perf_inkling --bin lunatic-local
    mkdir -p "$here/$arm"
    cp target/release/{lunatic-local,perf_inkling} "$here/$arm/"
    sha256sum "$here/$arm/"{lunatic-local,perf_inkling}
    date -u
done
