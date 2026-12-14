#!/bin/bash
# Run from the directory containing the isolated repo clone. Reuse probe/target.
# Arguments: run label, transformation mode, optional flags for perf_inkling
set -euo pipefail
here=$(realpath "$(dirname "$0")")
label=$1
mode=$2
shift 2
model=/home/manuel/data/inkling/models/Inkling-2-Mini
date -u
if ! test -d probe; then
    mkdir probe
    git -C repo archive HEAD | tar -x -C probe
    touch probe/.probe-root
fi
test -f probe/.probe-root
mkdir "$label"
# Overlay files from the working tree each run. Keep the live checkout unchanged.
for f in crates/cuda/{build.rs,src/{lib,runtime,runner,weights}.rs} crates/cli/src/bin/perf_inkling.rs; do
    cmp -s "repo/$f" "probe/$f" || cp "repo/$f" "probe/$f"
    sha256sum "repo/$f"
done
python3 "$here/00-probe.py" probe "$mode"
(
    cd probe
    sha256sum crates/cuda/src/runner.rs crates/cli/src/bin/perf_inkling.rs
    CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 /home/manuel/.cargo/bin/cargo build \
      --locked --no-default-features --features cuda --bin perf_inkling
)
cd "$label"
sha256sum ../probe/target/debug/perf_inkling
time ../probe/target/debug/perf_inkling --model "$model" --ctx 32768 --tp 1 --verify-parity "$@"
python3 "$here/02-compare.py" . >compare.csv
head -2 compare.csv
awk -F, '$5 != "0" && !seen[$1]++' compare.csv
date -u
