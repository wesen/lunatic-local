#!/bin/bash
# Simulate switching between other previously tested models, reading data into file cache only.
set -euo pipefail
here=$(realpath "$(dirname "$0")")
date -u
for fixture in weights/moe/*.gguf weights/flint/*.gguf; do
    grep -E '^(MemFree|MemAvailable|Cached):' /proc/meminfo
    stat -c '%s %n' "$fixture"
    time cat "$fixture" >/dev/null
    grep -E '^(MemFree|MemAvailable|Cached):' /proc/meminfo
    bash "$here/01-sample.sh" "$1" df2
done
date -u
