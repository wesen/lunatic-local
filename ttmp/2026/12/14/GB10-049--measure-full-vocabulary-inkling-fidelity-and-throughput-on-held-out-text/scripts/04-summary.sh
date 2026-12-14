#!/bin/bash
set -euo pipefail
date -u
for tag in gb49-serve gb49-reference gb49-native;do
    echo "$tag"
    test "$(cat "$tag.rc")" = 0
done
d=$(realpath "$(dirname "$0")")
sha256sum "$d/04-divergence.py" "$d/00-ids.json" gb49-serve.log
time python3 -u "$d/04-divergence.py" "$d/.external/dist" gb49-serve.log
date -u
