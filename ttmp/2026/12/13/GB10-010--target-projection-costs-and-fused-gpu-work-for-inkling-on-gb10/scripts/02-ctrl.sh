#!/bin/bash
# Static generated variants and executable live in this ticket on the Spark.
set -euo pipefail
date -u
here=$(realpath "$(dirname "$0")")
cd "$1"
test -f .probe-root
sha256sum crates/cuda/cu/{inkling2_norm_res.cu,inkling2_common.cuh,common.cuh}
python3 "$here/01-group.py" >"$here/group.cuh"
sha256sum "$here/group.cuh"
/usr/local/cuda/bin/nvcc -gencode arch=compute_121a,code=sm_121a -O3 -std=c++17 -diag-suppress 177 -Icrates/cuda/cu "$here/02-ctrl.cu" -o "$here/ctrl"
sha256sum "$here/ctrl"
if [[ "$2" = run ]]; then "$here/ctrl"; fi
date -u
