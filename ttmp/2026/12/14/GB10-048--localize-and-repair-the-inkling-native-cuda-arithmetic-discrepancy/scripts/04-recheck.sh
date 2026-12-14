#!/bin/bash
# Use the same fixture, CLI injector and one-row logits as GB10-045.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
s45=$(realpath "$here"/../../GB10-045--*/scripts)
s47=$(realpath "$here"/../../GB10-047--*/scripts)
tree=$1
test -f "$tree/.probe-root"
test "$(cat gb48-green.rc)" = 0
model=/home/manuel/data/inkling/models/Inkling-2-Mini
bin=$tree/target/debug/perf_inkling
date -u
case "$2" in
    fixed)
        bash "$s45/01-build.sh" "$tree"
        echo MATRIX
        for mask in 15 0;do
            date -u
            "$bin" --model "$model" --ctx 32768 --tp 1 --verify-parity --no-draft --factors "$mask" --both-histories
        done
        echo CONTROL
        "$bin" --model "$model" --ctx 32768 --tp 1 --verify-parity --draft df2 --factors 15 --both-histories
        ;;
    trace)
        bash "$here/00-trace.sh" "$tree" fixed
        bash "$here/01-align.sh" fixed:0:both:local fixed:0:both:free fixed:15:both:local
        ;;
    direct)
        bash "$s47/03-build.sh" "$tree"
        bash "$s47/03-native.sh" "$tree" direct
        ;;
    draft)
        test "$(cat gb48-direct.rc)" = 0
        bash "$s47/03-native.sh" "$tree" draft
        ;;
    *) exit 1;;
esac
date -u
