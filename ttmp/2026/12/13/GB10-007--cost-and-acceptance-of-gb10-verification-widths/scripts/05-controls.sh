#!/bin/bash
# Compare one of two policies. The server under test has its own measured round costs.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
serve="$here/../../GB10-004--exact-greedy-verification-for-native-inkling/scripts/15-serve.sh"
case "$2" in
    ref) bash "$serve" "$1" df2 ;;
    raw) INK_RAW_SPEC=1 bash "$serve" "$1" df2 ;;
    short) INK_NO_W16=1 bash "$serve" "$1" df2 ;;
    *) exit 1 ;;
esac
