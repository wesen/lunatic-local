#!/bin/bash
# Force only the capacity calculation to see the preexisting scratch reserve.
# No pressure allocation, OS setting or synthetic GPU status is used.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
(
    cd "$1"
    test -f .probe-root
    date -u
    r=crates/cuda/src/runtime.rs
    q=crates/cuda/src/qwen4_runner.rs
    test ! -e "$r.23" && test ! -e "$q.23"
    sha256sum "$r" "$q"
    cp "$r" "$r.23"
    cp "$q" "$q.23"
    trap 'mv "$r.23" "$r"; mv "$q.23" "$q"; touch "$r" "$q"' EXIT
    export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
    for mode in old current bounded; do
        python3 - "$mode" "$r" "$q" <<'PY'
import sys
from pathlib import Path
mode = sys.argv[1]
r,q=map(Path,sys.argv[2:])
def apply(p, pairs):
    s=Path(str(p)+'.23').read_text()
    for a,b in pairs:
        assert s.count(a)==1,a
        s=s.replace(a,b)
    p.write_text(s)
edits=[('let (free, total) = self.mem_info()?;', 'let (_observed, total) = self.mem_info()?; let free = 1_500_000_000usize;')]
if mode=='bounded':
    # Same result as the reader finding a non-"max" memory.max in an ancestor.
    edits.append(('if std::fs::read_to_string(dir.join("memory.max")).ok()?.trim() != "max" {','if std::fs::read_to_string(dir.join("memory.max")).ok()?.trim() != "simulated-bound" {'))
apply(r,edits)
apply(q,[('let free_after_w = ctx.memory_for_slots()?;', 'let free_after_w = 1_500_000_000usize;' if mode=='old' else 'let free_after_w = ctx.memory_for_slots()?;'),
         ('        let max_pools = slot_ctx_cap.', '        println!("CONTROL actual_free={} simulated_free=1500000000 effective={free_after_w} cap={slot_ctx_cap} fit={max_ctx_fit}",ctx.mem_info()?.0);\n        let max_pools = slot_ctx_cap.')])
PY
        echo "MODE $mode"
        sha256sum "$r" "$q"
        /home/manuel/.cargo/bin/cargo build --locked -p lunatic-local --no-default-features --features cuda --bin perf_qwen4_cuda
        cp target/debug/perf_qwen4_cuda "$here/limit-$mode"
        sha256sum "$here/limit-$mode"
    done
    date -u
)
