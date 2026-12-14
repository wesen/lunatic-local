#!/bin/bash
# Instrument an isolated CLI so every partition sees the same continuation.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
target=$1
test -f "$target/.probe-root"
cli=crates/cli/src/bin/perf_flint.rs
model=weights/flint/Flint-v1.1-NVFP4.gguf
args=(--model "$model" --tp 1 --ctx 8192 --chunk 2048 --prefill-parity --prompt-len 512)
date -u
sha256sum "$model" "$here/05-align.rs" "$target/$cli" "$target/crates/cuda/src/flint.rs" sampled/target/release/perf_flint
# Unmodified release following the common QSC expert scratch refactor.
sampled/target/release/perf_flint "${args[@]}"
(
    cd "$target"
    test ! -e "$cli.17"
    cp "$cli" "$cli.17"
    trap 'mv "$cli.17" "$cli"; touch "$cli"' EXIT
    python3 - "$cli" "$here/05-align.rs" <<'PY'
import sys
from pathlib import Path
p=Path(sys.argv[1])
s=p.read_text()
a=s.index("    if do_prefill_parity {")
b=s.index("    if do_prefix_test {",a)
p.write_text(s[:a]+Path(sys.argv[2]).read_text()+s[b:])
PY
    export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
    /home/manuel/.cargo/bin/cargo build --locked -p lunatic-local --no-default-features --features cuda --bin perf_flint
    sha256sum "$cli" target/debug/perf_flint
    cp target/debug/perf_flint "$here/probe-align"
)
for graph in 0 1; do
    echo "NO_GRAPH $graph"
    FLINT_NO_GRAPH=$graph "$here/probe-align" "${args[@]}"
done
date -u
