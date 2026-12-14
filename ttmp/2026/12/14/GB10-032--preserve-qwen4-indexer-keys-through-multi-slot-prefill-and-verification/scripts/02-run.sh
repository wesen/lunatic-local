#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
tree=$1
label=$2
test -f "$tree/.probe-root"
date -u
src=$tree/crates/cuda/src/qwen4_runner.rs
test ! -e "$src.32"
cp "$src" "$src.32"
trap 'mv "$src.32" "$src"; touch "$src"' EXIT
sha256sum "$src" "$here"/{00-probe,02-read}.rs
printf '\n' >> "$src"
cat "$here/02-read.rs" >> "$src"
cp "$tree/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/00-build.sh" "$here/00-build.sh"
bash "$here/00-build.sh" "$tree" "$label"
out="$here/observed"
mkdir -p "$out"
counts=(1 2)
extra=()
if [[ "$label" == serial ]]; then
    counts=(1)
    extra=(--serial-reference)
fi
for n in "${counts[@]}"; do
    echo "MODE $label-$n"
    base="$out/$label-$n"
    Q4_SSM_BF16=1 LUNATIC_SLOTS="$n" "$here/probe-$label" --model weights/q4 --no-draft \
        --ctx 8192 --chunk 4096 --verify-parity --iters 16 --output "$base" "${extra[@]}"
    for path in "$base"-*.bin; do
        sha256sum "$path"
        gzip -nc "$path" > "$path.gz"
    done
done
date -u
