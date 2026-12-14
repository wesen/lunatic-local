#!/bin/bash
# Check a negative control by reverting just the dispatch condition in the disposable tree.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
(
 cd probe
 test -f .probe-root
 src=crates/cuda/src/runner.rs
 cp "$src" runner-regression.rs
 trap 'cp runner-regression.rs "$src"' EXIT
 sed -i 's/|| (self.sm == Sm::Sm121a && save_verify_conv)//' "$src"
 sha256sum "$src"
 if CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1 /home/manuel/.cargo/bin/cargo test --locked \
       -p cuda --features cuda --lib gb10_gqa3 -- --test-threads=1 --nocapture; then
    echo "Negative control unexpectedly passed" >&2
    exit 1
 fi
)
echo '--- production dispatch ---'
bash "$here/07-tests.sh"
