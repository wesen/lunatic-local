#!/bin/bash
set -euo pipefail
tree=$1
d=$(realpath "$(dirname "$0")")
old=$tree/ttmp/2026/12/14/GB10-031--reconcile-native-qwen4-cuda-decoding-across-request-slots/scripts
test "$(cat "$tree/.probe-root")" = 1336786b4e3f19ff38d4f692e91c4de0d623f7be
mkdir -p "$d/.external"
cp "$old/01-build.sh" "$d/.external/"
python3 "$old/05-tp1.py" "$old/00-probe.rs" "$d/.external/single.rs"
python3 "$d/00-cases.py" "$tree/ttmp/2026/12/13/GB10-022--compare-qwen4-on-a-fixed-public-gb10-workload/scripts/inputs.json" "$d/.external/single.rs" "$d/.external/00-probe.rs"
date -u
sha256sum "$0" "$old"/{00-probe.rs,01-build.sh,05-tp1.py} "$d/00-cases.py"
for policy in base both;do
    bash "$d/.external/01-build.sh" "$tree" "$policy"
done
date -u
