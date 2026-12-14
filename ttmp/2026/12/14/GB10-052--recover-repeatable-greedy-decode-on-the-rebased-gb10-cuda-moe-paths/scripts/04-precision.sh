#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
test "$(cat gb52-verify.rc)" = 0
test "$(cat gb52-check.rc)" = 0
date -u
(
    cd order52
    time /home/manuel/.cargo/bin/cargo build --release --locked --no-default-features --features cuda -p lunatic-local --bin perf_flint
)
p=merge50/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts/06-prompt.sh
sha256sum "$p" order52/target/release/perf_flint
sed 's@merge50/target/release@order52/target/release@g' "$p" >"$d/.external/prompt.sh"
for round in forward reverse;do
    if test "$round" = reverse;then
        sed -i 's/in stock disabled dense routed both/in both routed dense disabled stock/' "$d/.external/prompt.sh"
    fi
    echo ORDER "$round"
    bash "$d/.external/prompt.sh" precision
done
date -u
