#!/bin/bash
# Run only for the one transition from the pre-rebase GB10 branch.
set -euo pipefail
dir=$1
ref=refs/heads/gb10-spark
old=85c2c4e33d49a0a7427c116814ba77a618a1e5fb
new=a23c8acd03e54ace33567a3880b059e7a0d41c3f
test "$(git remote get-url --push fork)" = ssh://git@github.com/wesen/lunatic-local.git
test "$(git rev-parse gb10-spark-v045)" = "$old"
test "$(git ls-remote --exit-code fork "$ref-v045"|cut -f1)" = "$old"
test "$(git ls-remote --exit-code fork "$ref"|cut -f1)" = "$old"
test "$(git -C "$dir" rev-parse main)" = "$new"
git fetch --no-tags "$dir" refs/heads/main
test "$(git rev-parse FETCH_HEAD)" = "$new"
git merge-base --is-ancestor 2f366c8 "$new"
git ls-tree 25b4d54 |grep -v $'\tttmp$' |cmp - <(git ls-tree "$new")
git update-ref "$ref" "$new" "$old"
git push "--force-with-lease=$ref:$old" fork "$ref:$ref"
git ls-remote --exit-code fork 'refs/heads/gb10-*'
test "$(git ls-remote --exit-code fork "$ref"|cut -f1)" = "$new"
echo "VERIFIED $ref $new"
