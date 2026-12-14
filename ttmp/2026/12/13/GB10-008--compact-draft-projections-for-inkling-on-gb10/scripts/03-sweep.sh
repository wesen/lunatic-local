#!/bin/bash
# Alternate full and compact draft heads on the same device. Mode labels stay in filenames.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
serve="$here/../../GB10-004--exact-greedy-verification-for-native-inkling/scripts/15-serve.sh"
tree=$1
label=$2
test -f "$tree/.probe-root"
i=0
date -u
for cap in full 36864 28672 61440 61440 28672 36864 full; do
    i=$((i+1))
    out="$label-$i-$cap.txt"
    test ! -e "$out"
    echo "START $i cap=$cap"
    if [[ "$cap" == full ]]; then
        INK_FULL_MTP=1 bash "$serve" "$tree/target/debug/36864" df2 >"$out" 2>&1
        if grep -q 'draft vocabulary:' "$out"; then exit 1; fi
    else
        bash "$serve" "$tree/target/debug/$cap" df2 >"$out" 2>&1
        grep "draft vocabulary: $cap rows" "$out"
    fi
    sha256sum "$out"
    grep '^MEDIANS ' "$out"
done
date -u
