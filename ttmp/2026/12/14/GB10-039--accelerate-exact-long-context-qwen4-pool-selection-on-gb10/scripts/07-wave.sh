#!/bin/bash
set -euo pipefail
test "$(cat gb39-test.rc)" = 0
exec bash repo/ttmp/2026/12/14/GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10/scripts/06-abba.sh hc38 score39
