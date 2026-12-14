#!/bin/bash
# Single GPU use. Only after the full service trial.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
tree=$1
date -u
for variant in base hc f32 both; do
    echo "BEGIN $variant build"
    bash "$here/01-build.sh" "$tree" "$variant"
    tests=(ablate)
    if test "$variant" = base; then tests=(primary graph mixed sample); fi
    if test "$variant" = both; then tests=(primary mixed sample sweep); fi
    for testname in "${tests[@]}"; do
        echo "BEGIN $variant $testname"
        bash "$here/01-run.sh" "$variant" "$testname"
        echo "END $variant $testname"
    done
done
date -u
