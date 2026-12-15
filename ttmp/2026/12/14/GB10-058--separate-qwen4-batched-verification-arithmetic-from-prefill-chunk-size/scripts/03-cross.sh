#!/bin/bash
# Complete the two-by-two comparison at chunk 64 using the same archived source.
set -euo pipefail
tree=$1
d=$(realpath "$(dirname "$0")")
g="$tree/ttmp/2026/12/14/GB10-043--size-qwen4-cuda-scratch-for-the-actual-verification-batch/scripts"
test "$(cat "$tree/.probe-root")" = 8b837d615b95ff034d5ad6509f54ece990f24ddd
runner="$tree/crates/cuda/src/qwen4_runner.rs"
test "$(git hash-object "$runner")" = 0c5f967947c74a2249cd83f5fe84883bd1510210
test ! -f "$runner.58"
cp "$runner" "$runner.58"
trap 'mv "$runner.58" "$runner"; touch "$runner"' EXIT
date -u
sha256sum "$0" "$runner" "$d/.external/00-probe.rs"
for variant in joint prompt; do
    python3 - "$runner" "$variant" <<'PY'
from pathlib import Path
import sys
p=Path(sys.argv[1])
s=Path(str(p)+".58").read_text()
rule="if batched { self.hc_batch_limit } else { self.chunk }"
assert s.count(rule)==1
# Prompt of 46 rows fits the allocated HC partials in every cell.
s=s.replace(rule, "self.hc_batch_limit" if sys.argv[2]=="joint" else "if !batched { self.hc_batch_limit } else { self.chunk }")
p.write_text(s)
PY
    sha256sum "$runner"
    python3 "$g/02-instrument.py" "$runner"
    python3 "$g/04-force.py" "$runner"
    python3 "$d/01-probe.py" "$runner"
    bash "$d/.external/00-build.sh" "$tree" "$variant"
    for trial in forced natural;do
        flags=()
        if test "$trial" = forced;then flags=(--pin-last);fi
        for slots in 2 8 64;do
            echo TEST "$trial" "$variant" "$slots" 64
            date -u
            LUNATIC_SLOTS=$slots "$d/.external/probe-$variant" --model weights/q4 --draft weights/draft \
                --ctx 2048 --verify-parity --chunk 64 "${flags[@]}"
            echo ENDTEST
        done
    done
done
date -u
