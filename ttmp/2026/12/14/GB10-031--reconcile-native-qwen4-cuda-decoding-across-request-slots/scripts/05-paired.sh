#!/bin/bash
# Recheck the existing controls at v0.4.8. Each comparison resets the ordinary oracle.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
tree=$1
date -u
cat "$tree/.probe-root"
trial() {
    echo "BEGIN $1 $2"
    bash "$here/01-run.sh" "$1" "$3"
    echo "END $1 $2"
}
for variant in base both; do
    echo "BEGIN $variant build"
    bash "$here/01-build.sh" "$tree" "$variant"
    for testname in primary sample reference sweep; do
        trial "$variant" "$testname" "$testname"
    done
done
Q4_NO_W16=1 trial both narrow primary
Q4_NO_MOE_M8=1 trial both no_m8 reference
Q4_NO_GRAPH=1 trial both eager reference
date -u
