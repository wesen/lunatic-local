#!/bin/bash
# Launch from the parent of a disposable GB10-002 tree. Prestage the 397a5f5 original as qwen4_dflash2.rs.33base.
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
tree=$1
test -f "$tree/.probe-root"
runner="$tree/crates/cuda/src/qwen4_runner.rs"
draft="$tree/crates/cuda/src/qwen4_dflash2.rs"
test ! -e "$draft.33" && test ! -e "$runner.33" || exit 2
cp "$draft" "$draft.33"
cp "$runner" "$runner.33"
restore(){
    cp "$draft.33" "$draft"
    cp "$runner.33" "$runner"
}
trap 'mv "$draft.33" "$draft"; mv "$runner.33" "$runner"; touch "$draft" "$runner"' EXIT
original="$tree/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/00-build.sh"
inputs="$tree/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/inputs.json"
sha256sum "$original" "$draft" "$draft.33base" "$runner" "$inputs" "$here"/{00-probe.rs,01-inspect.rs,01-arm.py,01-fixtures.py}
if [ "${2:-}" = check ]; then
    for k in base fill feedback large combined; do
        restore
        python3 "$here/01-arm.py" "$tree" "$k"
        echo "PARSE $k"
        for f in "$runner" "$draft"; do rustfmt +1.90.0 --edition 2021 --emit stdout < "$f" >/dev/null; done
    done
    python3 - "$tree/crates/cli/src/bin/perf_qwen4_cuda.rs" "$here/00-probe.rs" <<'PY' | rustfmt +1.90.0 --edition 2021 --emit stdout >/dev/null
import sys
from pathlib import Path
p,d=map(Path,sys.argv[1:])
s=p.read_text()
i=s.index('        if verify_parity {')
j=s.index('        if pp_len > 0 {',i)
print(s[:i]+d.read_text()+s[j:])
PY
    exit 0
fi
cp "$original" "$here/00-build.sh"
python3 "$here/01-fixtures.py" "$inputs" "$here/messages"
( cd "$tree"; CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 /home/manuel/.cargo/bin/cargo test -p cuda --locked --features cuda --lib qwen_prior_populates_every_projection_row )
for candidate in base fill feedback large combined; do
    restore
    python3 "$here/01-arm.py" "$tree" "$candidate"
    echo "BUILD $candidate"
    bash "$here/00-build.sh" "$tree" "$candidate"
done
run(){
    local arm=$1
    shift
    echo "ARM $arm$*"
    nvidia-smi --query-gpu=name,driver_version,utilization.gpu,clocks.current.sm,power.draw --format=csv
    date -u
    local binary=$arm
    if test "$arm" = full; then binary=fill; fi
    "$here/probe-$binary" --model weights/q4 --draft weights/draft --ctx 8192 --chunk 4096 \
        --verify-parity --iters 512 --cases "$here/messages" "$@"
    echo "ENDARM"
    date -u
}
run base
run fill
run feedback
run large
run combined
Q4_NO_SHORTLIST=1 run full
run fill --no-draft
run fill
