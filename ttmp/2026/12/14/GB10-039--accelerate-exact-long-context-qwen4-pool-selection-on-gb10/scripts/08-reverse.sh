#!/bin/bash
# Reverse the treatment labels after the first complete series. Retain all runs.
set -euo pipefail
test "$(cat gb39-wave.rc)" = 0
exec bash repo/ttmp/2026/12/14/GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10/scripts/06-abba.sh score39 hc38
