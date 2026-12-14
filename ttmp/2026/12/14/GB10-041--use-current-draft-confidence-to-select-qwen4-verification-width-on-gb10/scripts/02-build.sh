#!/bin/bash
# Run from the Spark workspace parent. Pass a fresh source tree and a ticket-local patch.
set -euo pipefail
tree=$1
d=$(realpath "$tree/$2/scripts")
test -f "$tree/.probe-root" && test -f "$d/02-candidate.py" || exit 1
cat "$tree/.probe-root"
s="$d/.external/paired"
test ! -e "$s/probe-base"
mkdir -p "$s"
inputs=ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/inputs.json
templates=repo/ttmp/2026/12/14/GB10-033--initialize-and-measure-the-qwen4-dflash2-vocabulary-on-gb10/scripts
builder=repo/ttmp/2026/12/13/GB10-024--seeded-speculative-qwen4-sampling-on-gb10/scripts/00-build.sh
date -u
sha256sum "$templates"/{00-probe.rs,01-fixtures.py} "$builder" "repo/$inputs" "$d/02-candidate.py"
python3 "$templates"/01-fixtures.py "repo/$inputs" "$s/messages"
cp "$templates/00-probe.rs" "$s/"
sed -e 's/cargo build -p/cargo build --release -p/' -e 's@target/debug/@target/release/@g' "$builder" >"$s/build.sh"
mkdir -p "$tree/$(dirname "$inputs")"
if test ! -e "$tree/$inputs"; then cp "repo/$inputs" "$tree/$inputs"; fi
cmp "$tree/$inputs" "repo/$inputs"
bash "$s/build.sh" "$tree" base
python3 "$d/02-candidate.py" "$tree"
bash "$s/build.sh" "$tree" trial
date -u
