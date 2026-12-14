#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
tree=$1
test -f "$tree/.probe-root"
test "$(cat gb47-build.rc)" = 0
model=/home/manuel/data/inkling/models/Inkling-2-Mini
bin=$tree/target/debug/perf_inkling
sha256sum "$bin" "$model"/{config.json,tokenizer.json} df2/config.json
date -u
mode=$2
case "$mode" in
    direct) args=(--no-draft) ;;
    draft) args=(--draft df2) ;;
    *) exit 1;;
esac
mkdir -p "$d/runs"
f="$d/runs/$mode.raw"
test ! -e "$f"
INK_FULL_MTP=1 "$bin" --model "$model" --ctx 32768 --tp 1 --verify-parity "${args[@]}" |tee "$f"
bash "$d/01-decode.sh" run <"$f"
date -u
