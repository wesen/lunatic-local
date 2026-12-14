#!/bin/bash
# Re-establish a plain HTTP reference after the normalization change.
set -euo pipefail
test "$(cat gb36-refresh.rc)" = 0
test "$(cat gb36-renew.rc)" = 0
here=$(realpath "$(dirname "$0")")
runner=repo/ttmp/2026/12/13/GB10-004--exact-greedy-verification-for-native-inkling/scripts/15-serve.sh
types=repo/ttmp/2026/12/13/GB10-006--replaying-public-inkling-single-user-benchmarks-on-dgx-spark/scripts/01-types.py
sha256sum "$runner" "$types" "$here/serial/lunatic-local"
echo PLAIN_SHORT
bash "$runner" "$here/serial" plain
echo PLAIN_TYPES
bash "$runner" "$here/serial" plain --client "$types" --reasoning-effort none
echo COMPLETE
