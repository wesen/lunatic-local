#!/bin/bash
# Same checkpoint and direct API. Use the repaired pool layout in every process.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
tree=$1
date -u
for variant in both wide; do
    echo "BEGIN $variant build"
    bash "$here/01-build.sh" "$tree" "$variant"
    for testname in reference twin sweep; do
        echo "BEGIN $variant $testname"
        bash "$here/01-run.sh" "$variant" "$testname"
        echo "END $variant $testname"
    done
done
date -u
