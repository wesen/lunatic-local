#!/bin/bash
set -euo pipefail
date -u
for p in libjpeg-turbo8 libjpeg-turbo8-dev libavformat60 libavcodec60 libavutil58 libswscale7 libswresample4 libhwloc15 liburing2 libcurl4t64; do
    dpkg-query -W -f='${Package} ${Version} ${Status}\n' "$p" 2>/dev/null || echo "not installed $p"
done
for p in libjpeg-turbo8-dev libjpeg8-dev libavformat-dev libavcodec-dev libavutil-dev libswscale-dev libswresample-dev libhwloc-dev liburing-dev libcurl4-openssl-dev; do
    echo "PKG $p"
    apt-cache show "$p" | grep -E '^(Version|Filename|Depends|SHA256):' | cut -c1-220
done
pkg-config --help | grep 'define-prefix' || true
git ls-remote --exit-code https://github.com/Neroued/ninfer.git refs/heads/master
date -u
