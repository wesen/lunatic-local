#!/bin/bash
# Repeat the GB10-029 saturation ABBA on a pair of release binaries.
set -euo pipefail
test "$(cat gb50-release.rc)" = 0
if [[ "$2" == hc38 ]];then test "$(cat gb38-test.rc)" = 0;fi
exec bash repo/ttmp/2026/12/14/GB10-029--parallelize-qwen4-dflash2-ring-attention-on-gb10/scripts/06-abba.sh "$1" "$2"
