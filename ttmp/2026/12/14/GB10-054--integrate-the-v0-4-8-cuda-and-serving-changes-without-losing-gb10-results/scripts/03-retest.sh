#!/bin/bash
set -euo pipefail
base=repo/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts
test "$(cat fix54/.probe-root)" = 43ed07de0896ae25f42db94ab35f48ac8664dfef
date -u
sha256sum fix54/crates/{serve/tests/pure.rs,cuda/tests/pp_qwen4_parity.rs,model/tests/qwen4_q4km.rs,serve/src/lib.rs}
bash "$base/03-test.sh" fix54
date -u
