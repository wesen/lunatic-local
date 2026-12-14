#!/bin/bash
# From the workspace parent. Example: bash repo/.../02-types.sh rows plain
set -euo pipefail
here=$(realpath "$(dirname "$0")")
serve="$here/../../GB10-004--exact-greedy-verification-for-native-inkling/scripts/15-serve.sh"
bash "$here/00-source.sh"
bash "$serve" "$1/target/release" "$2" --client "$here/01-types.py" --reasoning-effort none
