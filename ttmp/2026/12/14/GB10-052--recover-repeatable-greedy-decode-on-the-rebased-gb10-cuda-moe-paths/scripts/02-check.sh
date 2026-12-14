#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
date -u
test "$(cat gb52-compile.rc)" = 0
echo ORIGINAL
"$d/.external/test-merge50"
echo CORRECTED
"$d/.external/test-order52" check
date -u
