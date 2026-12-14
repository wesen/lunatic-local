#!/bin/bash
# Only read source and documented requests from the public comparison repository.
set -euo pipefail
date -u
rev=dc60e8e94c3562386389b3ded024223e7000ffd1
path=/home/manuel/code/others/llms/ninfer
git --version
git ls-remote --exit-code https://github.com/Neroued/ninfer.git refs/heads/master
if [[ ! -e "$path" ]]; then
    git clone --depth 1 --quiet https://github.com/Neroued/ninfer.git "$path"
    if ! git -C "$path" cat-file -e "$rev^{commit}"; then
        git -C "$path" fetch --quiet --depth 1 origin "$rev"
    fi
fi
git -C "$path" log -1 --format='%H %s' "$rev"
git -C "$path" ls-tree -r --name-only "$rev" | grep -Ei 'license|qwen4.*(bench|test|md|json)|bench.*qwen4|workload'
git -C "$path" status --short
date -u
