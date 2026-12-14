#!/bin/bash
# Prepare a reviewable branch without touching the research branch or its index.
# Run from the engine repository root. Only update the fork on an explicit "push".
set -euo pipefail
base=9ce565ee775e8e487afc2bd94ff631d555b9a2e9
previous=2c4b7b6cf90eda04540b6b8c34a2fbb591322d43
fork=ssh://git@github.com/wesen/lunatic-local.git
name=gb10-spark
here=$(realpath "$(dirname "$0")")
test "$(git rev-parse --show-toplevel)" = "$PWD"
test "$(git branch --show-current)" = main
head=$(git rev-parse HEAD)
git merge-base --is-ancestor "$base" "$head"
merges=$(git rev-list --count --merges "$base..$head")
git check-ignore -q "$here/.external/example"
mkdir -p "$here/.external"
d=$(mktemp -d "$here/.external/code.XXXXXX")
git clone --bare --no-tags --no-local --quiet --single-branch --branch main . "$d"
test "$(git -C "$d" rev-parse refs/heads/main)" = "$head"
git -C "$d" filter-repo --quiet --path ttmp/ --invert-paths --refs "$base..refs/heads/main"
tip=$(git -C "$d" rev-parse refs/heads/main)
git -C "$d" merge-base --is-ancestor "$base" "$tip"
# The first public projection must survive subsequent upstream merges unchanged.
git -C "$d" merge-base --is-ancestor "$previous" "$tip"
test "$merges" = "$(git -C "$d" rev-list --count --merges "$base..$tip")"
test "$(git -C "$d" rev-list --count "$base..$tip" -- ttmp)" = 0
code=$(git rev-list --count "$base..$head" -- . ':!ttmp')
test "$code" = "$(git -C "$d" rev-list --count "$base..$tip")"
# Compare every root entry, including mode and object ID, excluding the ticket directory.
git ls-tree "$head" |grep -v $'\tttmp$' >"$d/expected-root"
git -C "$d" ls-tree "$tip" |cmp "$d/expected-root" -
git -C "$d" diff --check "$base" "$tip"
git -C "$d" log --format='%h %s' --reverse "$base..$tip"
echo "WORK $d"
echo "RESEARCH $head"
echo "PUBLISH $tip commits $code"
if test "${1:-check}" = push;then
    test "$(git remote get-url --push fork)" = "$fork"
    git fetch --no-tags "$d" "refs/heads/main:refs/heads/$name"
    test "$(git rev-parse "$name")" = "$tip"
    git push fork "refs/heads/$name:refs/heads/$name"
    remote=$(git ls-remote --exit-code fork "refs/heads/$name" |cut -f1)
    test "$tip" = "$remote"
    echo "VERIFIED $remote"
fi
