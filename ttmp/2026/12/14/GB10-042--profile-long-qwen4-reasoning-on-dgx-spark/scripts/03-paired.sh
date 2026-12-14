#!/bin/bash
# Replay the same 65,536-token trajectory on the original source with only the QSA change.
set -euo pipefail
d=$(realpath "$(dirname "$0")")
tree=$(realpath "$1")
test -f "$tree/.probe-root"
a="$tree/crates/cuda/src/qwen4_runner.rs"
b="$tree/crates/cuda/cu/qwen4_qsa.cu"
date -u
grep -F -x "$(sha256sum "$d/probe-base")" gb42-base.log | sha256sum -c
cd "$tree"
head -2 "$d/03-local.txt" | sha256sum -c
gzip -dc "$d/03-select.patch.gz" | git apply --check --no-index
cd - >/dev/null
case "$2" in
    a1|a2) bash "$d/01-run.sh" "$tree" run "$2" base ;;
    b1)
        test ! -e "$a.keep42" && test ! -e "$b.keep42" || exit 1
        cp "$a" "$a.keep42"
        cp "$b" "$b.keep42"
        trap 'mv "$a.keep42" "$a"; mv "$b.keep42" "$b"; touch "$a" "$b"' EXIT
        (
            cd "$tree"
            gzip -dc "$d/03-select.patch.gz" | git apply --no-index
            sed -n '3,4p' "$d/03-local.txt" | sha256sum -c
        )
        bash "$d/01-run.sh" "$tree" build b1 ;;
    b2) bash "$d/01-run.sh" "$tree" run b2 b1 ;;
    profile) bash "$d/01-run.sh" "$tree" profile selected b1 ;;
    *) exit 1 ;;
esac
date -u
