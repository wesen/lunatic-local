#!/bin/bash
# Single download at a time, only the approved public model data.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
df -B1 .
python3 -u "$here/02-fetch.py" "$@"
df -B1 .
