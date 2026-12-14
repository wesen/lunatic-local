#!/bin/bash
# Run from the parent of a fresh archive populated by 02-stage.sh.
# Keep the original test scripts intact. The first stage also checks newly added upstream tests.
set -euo pipefail
tree=$1
rev=$2
d=repo/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts
date -u
test "$(cat "$tree/.probe-root")" = "$rev"
( cd "$tree"; sha256sum -c --quiet .files.sha256 )
echo "VERIFY $rev"
sha256sum "$0" "$d"/{02-spark,03-test,04-release}.sh
bash "$d/02-spark.sh" "$tree"
bash "$d/03-test.sh" "$tree"
bash "$d/04-release.sh" "$tree"
( cd "$tree"; sha256sum -c --quiet .files.sha256 )
date -u
