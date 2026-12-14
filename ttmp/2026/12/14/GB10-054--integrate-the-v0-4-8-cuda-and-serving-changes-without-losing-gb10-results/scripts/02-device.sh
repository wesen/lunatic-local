#!/bin/bash
# All commands run sequentially from the Spark parent. Keep separate return codes.
set -euo pipefail
base=repo/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts
test "$(cat pre54/.probe-root)" = 2c4b7b6cf90eda04540b6b8c34a2fbb591322d43
test "$(cat merge54/.probe-root)" = be2a8b830ce60da836114e18a72013eda0c19434
echo "TEST $1"
date -u
case "$1" in
    test)
        bash "$base/02-spark.sh" merge54
        bash "$base/03-test.sh" merge54 ;;
    release) bash "$base/04-release.sh" pre54 merge54 ;;
    *) exit 1 ;;
esac
date -u
