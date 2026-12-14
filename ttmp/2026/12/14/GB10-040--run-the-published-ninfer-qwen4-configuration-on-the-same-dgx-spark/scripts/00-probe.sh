#!/bin/bash
set -euo pipefail
date -u
uname -m
df -B1 .
for binary in cmake ninja g++ git pkg-config dpkg-deb; do
    if command -v "$binary"; then "$binary" --version | sed -n '1p'; fi
done
/usr/local/cuda/bin/nvcc --version
for package in libjpeg libavformat libavcodec libavutil libswscale hwloc liburing libcurl; do
    printf "%s " "$package"
    pkg-config --modversion "$package" 2>/dev/null || echo missing
done
for p in libjpeg-dev libavformat-dev libavcodec-dev libavutil-dev libswscale-dev libhwloc-dev liburing-dev libcurl4-openssl-dev ninja-build cmake; do
    apt-cache policy "$p" | sed -n '1,3p'
done
date -u
