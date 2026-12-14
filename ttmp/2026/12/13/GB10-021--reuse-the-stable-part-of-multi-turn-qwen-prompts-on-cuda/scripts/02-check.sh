#!/bin/bash
set -euo pipefail
here=$(realpath "$(dirname "$0")")
s16=$(dirname "$(dirname "$here")")/GB10-016--routed-qwen3-6-experts-on-the-gb10-cuda-path/scripts
bash "$s16/05-parity.sh" "$1"
bash "$s16/04-build.sh" "$1"
bash "$here/00-build.sh" "$1" "$2"
bash "$here/01-probe.sh" "$2"
