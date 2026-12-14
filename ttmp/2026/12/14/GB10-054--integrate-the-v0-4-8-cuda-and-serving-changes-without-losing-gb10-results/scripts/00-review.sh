#!/bin/bash
# Preview the original non-mutating merge and show all overlaps.
set -euo pipefail
base=2f366c82afd8957118ec0a5f4e38f74fd9995d72
mine=883b1e0d0de2cd69b91667021784b5998b60e0ba
theirs=9ce565ee775e8e487afc2bd94ff631d555b9a2e9
git --version
git merge-base "$mine" "$theirs"
test "$(git merge-base "$mine" "$theirs")" = "$base"
test "$(git merge-tree --write-tree "$mine" "$mine")" = "$(git rev-parse "$mine^{tree}")"
git log --format='%H %aI %s' --reverse "$base..$theirs"
git diff --shortstat "$base" "$theirs"
echo "OVERLAP"
comm -12 <(git diff --name-only "$base" "$mine" |sort) <(git diff --name-only "$base" "$theirs"|sort)
echo "PREVIEW"
rc=0
git merge-tree --write-tree --name-only "$mine" "$theirs" || rc=$?
test "$rc" = 1
echo "CUDA_PATHS"
git diff --numstat "$base" "$theirs" -- crates/cuda crates/serve
echo "UNCHANGED REFERENCE BLOBS"
for f in crates/cuda/src/qwen4_runner.rs crates/cuda/src/qwen4_dflash2.rs \
        crates/cuda/cu/qwen4_{qsa,hc_ple,dflash2}.cu crates/cuda/cu/inkling2_{mtp,attn}.cu;do
    git diff --exit-code "$base" "$theirs" -- "$f"
    git ls-tree "$theirs" "$f"
done
