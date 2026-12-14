#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
bash "$d/03-kernel.sh"
bash "$d/00-run.sh" suite
