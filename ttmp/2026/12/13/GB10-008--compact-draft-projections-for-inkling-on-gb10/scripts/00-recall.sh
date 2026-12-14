#!/bin/bash
set -euo pipefail
date -u
OPENBLAS_NUM_THREADS=1 python3 "$(dirname "$0")/00-recall.py" gb7-fp8.log
date -u
