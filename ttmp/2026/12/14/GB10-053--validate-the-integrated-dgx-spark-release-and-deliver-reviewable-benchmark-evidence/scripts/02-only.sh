#!/bin/bash
# From the Spark experiment parent, build the measurement binaries independently of the PP simulator.
set -euo pipefail
tree=$1
rev=$2
d=repo/ttmp/2026/12/14/GB10-050--rebase-the-dgx-spark-implementation-and-preserve-public-research-history/scripts
date -u
test "$(cat "$tree/.probe-root")" = "$rev"
( cd "$tree"; sha256sum -c --quiet .files.sha256 )
echo "VERIFY $rev"
sha256sum "$0" "$d/04-release.sh"
bash "$d/04-release.sh" "$tree"
( cd "$tree"; sha256sum -c --quiet .files.sha256 )
date -u
