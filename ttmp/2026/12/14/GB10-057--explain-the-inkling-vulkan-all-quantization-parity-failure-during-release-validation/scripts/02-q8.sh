#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
for width in 0 1;do
  echo "TWO_ROWS $width"
  LUNATIC_Q8_TWO_ROWS=$width bash "$d/00-run.sh" stages
done
