#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
wrap=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh
date -u
sha256sum "$0" "$wrap" repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/07-stream.py \
    merge50/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts/05-client.py "$d/02-http.py"
(
    cd chat51
    test "$(cat .probe-root)" = 0e1fd35ade61d0446b2851d993cd7cedf1ee51b6
    sha256sum crates/serve/{src/lib.rs,src/http.rs,tests/pure.rs} crates/model/src/qwen35_metal.rs
    time /home/manuel/.cargo/bin/cargo build --release --locked -p lunatic-local --no-default-features --features cuda --bin lunatic-local
)
# Isolate prompt behavior from the launch comparison in GB10-052.
for family in dense moe; do
    for tree in merge50 chat51;do
        echo TRIAL "$family" "$tree"
        INK_NO_PDL=1 bash "$wrap" "$tree/target/release" "$family" plain 8192 1 --client "$d/02-http.py" "$family"
        echo ENDTRIAL "$family" "$tree"
    done
done
date -u
