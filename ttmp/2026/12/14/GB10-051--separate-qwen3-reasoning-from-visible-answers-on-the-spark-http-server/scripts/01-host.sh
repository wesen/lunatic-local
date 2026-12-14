#!/bin/bash
set -euo pipefail
git rev-parse HEAD
sha256sum crates/serve/{src/lib.rs,src/http.rs,tests/pure.rs}
bash ttmp/2026/12/14/GB10-035--split-flint-reasoning-and-final-content-in-openai-chat-responses/scripts/01-host.sh "$@"
