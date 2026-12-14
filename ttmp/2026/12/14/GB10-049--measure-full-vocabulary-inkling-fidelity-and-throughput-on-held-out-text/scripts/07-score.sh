#!/bin/bash
set -euo pipefail
date -u
test "$(cat gb49-capture.rc)" = 0
here=$(realpath "$(dirname "$0")")
root=prob49/ttmp/2026/12/14/GB10-049--measure-full-vocabulary-inkling-fidelity-and-throughput-on-held-out-text/scripts/.external/dist
sha256sum "$here"/{07-score.py,04-divergence.py} gb49-{capture,serve}.log
time python3 -u "$here/07-score.py" "$root" "$here/.external/gb49-capture" gb49-capture.log gb49-serve.log
date -u
