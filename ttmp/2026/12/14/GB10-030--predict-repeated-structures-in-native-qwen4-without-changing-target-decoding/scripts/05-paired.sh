#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
date -u
for trial in a1 b1 b2 a2; do
    mode=$1
    if [[ "$trial" = b* ]]; then mode=$2; fi
    echo "TRIAL $trial $mode"
    head -1 /proc/stat
    bash "$here/00-run.sh" "$mode" --iters 2304
    head -1 /proc/stat
done
date -u
