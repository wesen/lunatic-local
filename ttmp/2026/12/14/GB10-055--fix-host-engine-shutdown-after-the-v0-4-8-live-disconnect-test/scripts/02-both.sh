#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
for mode in upstream fixed;do echo "CASE $mode";bash "$d/02-order.sh" "$mode";done
