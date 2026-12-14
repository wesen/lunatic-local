#!/bin/bash
# Restore the older dense GEMM policy to distinguish prefill rounding from PDL.
set -euo pipefail
wrap=repo/ttmp/2026/12/13/GB10-011--gb10-validation-across-cuda-model-families/scripts/08-serve.sh
test "$(cat gb52-verify.rc)" = 0
date -u
sha256sum "$0" "$wrap" order52/target/release/lunatic-local
i=0
for hmma in 0 1 1 0; do
    i=$((i+1))
    echo TRIAL flint "$i" "$hmma"
    LUNATIC_NVFP4_HMMA=$hmma INK_NO_PDL=0 bash "$wrap" order52/target/release flint plain 8192 1 single
    echo ENDTRIAL flint "$i" "$hmma"
done
date -u
