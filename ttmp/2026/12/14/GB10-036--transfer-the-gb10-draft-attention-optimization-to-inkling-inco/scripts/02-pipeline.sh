#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
test "$(cat gb36-hardware.rc)" = 0 || exit 2
test "$(grep -c '^SAME_QWEN ' gb36-hardware.log)" = 6 || exit 3
bash "$here/02-release.sh" "$1"
bash "$here/03-compare.sh" "$1"
