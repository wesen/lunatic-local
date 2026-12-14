#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
sha256sum crates/{model/tests/qwen4_q4km,cuda/tests/pp_qwen4_parity,serve/tests/pure}.rs
for suite in model default api;do
    echo "SUITE $suite"
    bash "$d/02-default.sh" "$suite"
done
