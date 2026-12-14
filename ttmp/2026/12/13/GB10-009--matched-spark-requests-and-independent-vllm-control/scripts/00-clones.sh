#!/bin/bash
# Run locally. Never change an existing checkout. Use git show REV:path for all comparisons.
set -euo pipefail
date -u
base=/home/manuel/code/others/llms
git --version
fetch_project() {
    local repo=$1 rev=$2 path=$base/$3
    printf 'repo=%s revision=%s path=%s\n' "$repo" "$rev" "$path"
    if [[ ! -e "$path" ]]; then
        git clone --quiet --depth 1 "https://github.com/$repo.git" "$path"
        if ! git -C "$path" cat-file -e "$rev^{commit}"; then
            git -C "$path" fetch --quiet --depth 1 origin "$rev"
        fi
    fi
    git -C "$path" log -1 --format='%H %s'
    git -C "$path" log -1 --format='%H %s' "$rev"
    git -C "$path" status --short
}
fetch_project sxuff/inkling-2-mini-spark 8a4ed98b6b6d8e493adb569640194b4a36c5c4a2 inkling-2-mini-spark
fetch_project tonyd2wild/Inkling-2-Mini-NVFP4-DGX-Spark 2fe0eb57429013c0ccb1c6535339ae61a9e44d9a Inkling-2-Mini-NVFP4-DGX-Spark
fetch_project z-lab/dflash 1a3834c3bcadca24a3b996ef102ec8dd957514a0 dflash
date -u
