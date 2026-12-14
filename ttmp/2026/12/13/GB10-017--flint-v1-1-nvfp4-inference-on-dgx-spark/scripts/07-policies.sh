#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
root=$(realpath "$1")
test -f "$root/.probe-root"
cli="$root/crates/cli/src/bin/perf_flint.rs"
ops="$root/crates/cuda/src/qsc_cuda.rs"
test ! -e "$cli.17policy" && test ! -e "$ops.17policy" || exit 1
cp "$cli" "$cli.17policy"
cp "$ops" "$ops.17policy"
trap 'mv "$cli.17policy" "$cli"; mv "$ops.17policy" "$ops"; touch "$cli" "$ops"' EXIT
date -u
model=weights/flint/Flint-v1.1-NVFP4.gguf
sha256sum "$model" "$cli" "$ops" "$d/05-align.rs" "$d/07-policies.py"
for variant in stock dense expert both; do
    echo "POLICY $variant"
    python3 "$d/07-policies.py" "$root" "$d" "$variant"
    (
        cd "$root"
        export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
        /home/manuel/.cargo/bin/cargo build --locked -p lunatic-local --no-default-features --features cuda --bin perf_flint
        sha256sum target/debug/perf_flint
    )
    "$root/target/debug/perf_flint" --model "$model" --tp 1 --ctx 8192 --chunk 2048 --prefill-parity --prompt-len 512
    date -u
done
