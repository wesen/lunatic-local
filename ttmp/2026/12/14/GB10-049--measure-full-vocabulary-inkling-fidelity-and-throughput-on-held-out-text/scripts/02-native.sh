#!/bin/bash
set -euo pipefail
test "$(cat gb49-build.rc)" = 0
d=$(realpath "$(dirname "$0")")/.external
model=/home/manuel/data/inkling/models/Inkling-2-Mini
mkdir -p "$d/dist"
df -B1 "$d"
needed=$((18*768*200058*4))
test "$(df --output=avail -B1 "$d" |tail -1)" -gt "$needed"
date -u
sha256sum "$d"/{original,clipped} "$model"/config.json
for arm in original clipped;do
    echo RUN "$arm"
    mkdir -p "$d/dist/$arm"
    cd "$d/dist/$arm"
    masks=(15 0)
    if test "$arm" = clipped; then masks+=(14 13 11 7 1 2 4 8 3 5 6 9 10 12);fi
    for mask in "${masks[@]}";do
        date -u
        test ! -e "m$mask.bin"
        "$d/$arm" --model "$model" --ctx 32768 --tp 1 --verify-parity --no-draft --factors "$mask"
        test "$(stat -c %s "m$mask.bin")" = "$((768*200058*4))"
        sha256sum "m$mask.bin"
    done
done
date -u
