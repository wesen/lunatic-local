#!/bin/bash
# Reuse the same server and client with caching as the only changed control.
set -euo pipefail
runner=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh
bin="$1/target/release"
tag="$2"
for arm in off1 on1 on2 off2; do
    echo "ARM $arm"
    case "$arm" in
        off*) INK_NO_PREFIX_CACHE=1 bash "$runner" "$bin" ink df2 32768 1 long single >"$tag-$arm.log" 2>&1 ;;
        on*) bash "$runner" "$bin" ink df2 32768 1 long single >"$tag-$arm.log" 2>&1 ;;
    esac
    sha256sum "$tag-$arm.log"
    date -u
done
