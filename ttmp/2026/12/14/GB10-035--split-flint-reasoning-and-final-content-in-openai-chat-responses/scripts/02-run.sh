#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
tree=$1
shared="$tree/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts"
test -f "$tree/.probe-root"
date -u
sha256sum "$tree"/crates/serve/{src/http.rs,tests/pure.rs} "$shared"/{07-stream.py,08-serve.sh} "$here/02-expected.json"
python3 "$here/02-client.py" 0 "$shared/07-stream.py"
(
    cd "$tree"
    export CARGO_PROFILE_DEV_DEBUG=0 CARGO_PROFILE_DEV_OPT_LEVEL=1
    /home/manuel/.cargo/bin/cargo test --locked -p serve --no-default-features --features cuda --test pure -- --test-threads=1
    /home/manuel/.cargo/bin/cargo build --locked -p lunatic-local --no-default-features --features cuda --bin lunatic-local
)
bash "$shared/08-serve.sh" "$tree/target/debug" flint plain 16384 1 --client "$here/02-client.py" "$shared/07-stream.py"
date -u
