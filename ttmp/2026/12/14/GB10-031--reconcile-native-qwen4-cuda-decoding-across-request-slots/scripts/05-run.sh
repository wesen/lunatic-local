#!/bin/bash
# Keep the v0.4.7 probe unchanged and compile only the single-device worker in the v0.4.8 harness.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
mkdir -p "$d/.external"
cp "$d"/{01-build.sh,01-run.sh,05-paired.sh} "$d/.external/"
python3 "$d/05-tp1.py" "$d/00-probe.rs" "$d/.external/00-probe.rs"
bash "$d/.external/05-paired.sh" "$1"
