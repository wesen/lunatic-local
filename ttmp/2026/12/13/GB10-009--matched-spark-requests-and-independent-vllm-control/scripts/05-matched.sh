#!/bin/bash
# The only changes are to prompt and stream framing, never target or proposer numerics.
set -euo pipefail
home=$PWD
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
date -u
a=crates/serve/src/lib.rs
b=crates/serve/src/http.rs
test ! -e "$a.gb9" && test ! -e "$b.gb9" || exit 1
sha256sum "$a" "$b" crates/cuda/src/runner.rs
cp "$a" "$a.gb9"
cp "$b" "$b.gb9"
trap 'cd "$home/$1"; mv "$a.gb9" "$a"; mv "$b.gb9" "$b"; touch "$a" "$b"' EXIT
python3 "$here/05-matched.py"
sha256sum "$a" "$b"
export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
/home/manuel/.cargo/bin/cargo build --locked --no-default-features --features cuda --bin lunatic-local
sha256sum target/debug/lunatic-local
cd "$home"
serve=repo/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/15-serve.sh
client=repo/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/01-types.py
bash "$serve" "$1/target/debug" "$2"
bash "$serve" "$1/target/debug" "$2" --client "$client" --reasoning-effort none
date -u
