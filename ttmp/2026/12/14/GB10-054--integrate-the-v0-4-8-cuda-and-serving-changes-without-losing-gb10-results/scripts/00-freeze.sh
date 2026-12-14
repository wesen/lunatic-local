#!/bin/bash
# Keep both versions of the already published v0.4.7 work. No reference is replaced.
set -euo pipefail
r=883b1e0d0de2cd69b91667021784b5998b60e0ba
c=2c4b7b6cf90eda04540b6b8c34a2fbb591322d43
date -u
test "$(git remote get-url --push fork)" = ssh://git@github.com/wesen/lunatic-local.git
for name in gb10-research gb10-spark; do
    ref=refs/heads/$name
    tip=$c
    if [[ "$name" == gb10-research ]];then tip=$r;fi
    test "$(git ls-remote --exit-code fork "$ref"|cut -f1)" = "$tip"
    if ! git show-ref --verify --quiet "$ref-v047"; then git branch "$name-v047" "$tip"; fi
    test "$(git rev-parse "$ref-v047")" = "$tip"
done
git diff --exit-code "$r" "$c" -- . ':!ttmp'
git push fork gb10-research-v047 gb10-spark-v047
git ls-remote --exit-code fork 'refs/heads/gb10-*'
for k in gb10-research-v047 gb10-spark-v047;do
    test "$(git ls-remote --exit-code fork "refs/heads/$k"|cut -f1)" = "$(git rev-parse "$k")"
    echo VERIFIED "$k" "$(git rev-parse "$k")"
done
date -u
