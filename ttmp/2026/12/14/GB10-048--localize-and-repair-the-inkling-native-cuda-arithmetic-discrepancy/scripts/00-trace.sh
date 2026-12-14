#!/bin/bash
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
files=(crates/cli/src/bin/perf_inkling.rs crates/cuda/src/runner.rs crates/cuda/src/runtime.rs)
sha256sum "${files[@]}" "$here"/00-{instrument.py,trace.sh}
for f in "${files[@]}";do test ! -e "$f.48";cp "$f" "$f.48";done
restore() {
    for f in "${files[@]}";do mv "$f.48" "$f";touch "$f";done
}
trap restore EXIT
python3 "$here/00-instrument.py"
sha256sum "${files[@]}"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build --locked -p lunatic-local --no-default-features --features cuda --bin perf_inkling
bin=$(realpath target/debug/perf_inkling)
sha256sum "$bin"
if test "$2" = build;then exit 0;fi
model=/home/manuel/data/inkling/models/Inkling-2-Mini
for mask in 0 15;do
    d="$here/$2-$mask"
    mkdir "$d"
    (
       cd "$d"
       "$bin" --model "$model" --ctx 32768 --tp 1 --verify-parity --no-draft --factors "$mask"
       find . -type f -name 'v*' |wc -l
       du -sh .
       sha256sum v* | sha256sum
    )
done
date -u
