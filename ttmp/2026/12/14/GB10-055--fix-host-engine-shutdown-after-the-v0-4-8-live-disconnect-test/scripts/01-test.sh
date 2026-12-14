#!/bin/bash
# Compare the unmodified 0.4.8 test against the integrated source, then rerun all pure server tests.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
sdk=$(realpath "ttmp/2026/12/14/GB10-054--integrate-the-v0-4-8-cuda-and-serving-changes-without-losing-gb10-results/scripts/.external/ci")
test -x "$sdk/usr/bin/glslc"
export PATH="$sdk/usr/bin:/home/manuel/.cargo/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$sdk/usr/lib/x86_64-linux-gnu"
date -u
case "$1" in
    upstream)
        origin=9ce565ee775e8e487afc2bd94ff631d555b9a2e9
        d="$here/.external/upstream"
        mkdir -p "$d"
        git archive "$origin" Cargo.toml Cargo.lock README.md crates | tar -xf - -C "$d"
        echo "SOURCE $origin"
        cd "$d" ;;
    fixed|suite)
        git rev-parse HEAD
        git diff --check -- crates/serve/src/lib.rs ;;
    *) exit 1;;
esac
sha256sum crates/serve/{tests/pure.rs,src/lib.rs,src/http.rs}
cargo +1.90.0 --version
if [[ "$1" = suite ]];then
    cargo +1.90.0 test --locked -p serve --test pure -- --test-threads=1 --nocapture
else
    cargo +1.90.0 test --locked -p serve --test pure issue27_live_http_qwen4_messages_and_tcp_disconnect_cancels_generation \
        -- --exact --test-threads=1 --nocapture
fi
date -u
