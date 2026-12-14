#!/bin/bash
# From the Spark workspace parent. A fresh process and separate raw log per arm.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
serve="$here/../../GB10-004--exact-greedy-verification-for-native-inkling/scripts/15-serve.sh"
i=0
for mode in dspark df2 df2 dspark; do
    i=$((i+1))
    log="$2-$i-$mode.txt"
    test ! -e "$log"
    echo "GO $log"
    bash "$serve" "$1/target/release" "$mode" 2>&1 | tee "$log"
    sha256sum "$log"
done
