#!/bin/bash
set -euo pipefail
date -u
cargo +1.90.0 --version
sha256sum crates/serve/{src/http.rs,tests/pure.rs}
cargo +1.90.0 test --locked -p serve --no-default-features --test pure "$@" -- --test-threads=1
date -u
