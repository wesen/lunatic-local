#!/bin/bash
# Use the release CI shader compiler in a private extraction directory on Linux amd64.
set -euo pipefail
date -u
git rev-parse HEAD
d=$(realpath "$(dirname "$0")")/.external/ci
mkdir -p "$d"
pkg=https://packages.lunarg.com/vulkan/1.4.313/pool/main/s/shaderc/shaderc_2025.2~rc1-1lunarg22.04-1_amd64.deb
digest=53a024e2939e13e86caa49930450f38fdfbc528e129d8ecffc142d7e5ff27d5c
grep -F "$pkg" .github/workflows/ci.yml
grep -F "$digest" .github/workflows/ci.yml
if test ! -f "$d/shaderc.deb";then curl -fsSL "$pkg" -o "$d/shaderc.deb";fi
echo "$digest  $d/shaderc.deb"|sha256sum -c
if test ! -x "$d/usr/bin/glslc";then dpkg-deb -x "$d/shaderc.deb" "$d";fi
export PATH="$d/usr/bin:/home/manuel/.cargo/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$d/usr/lib/x86_64-linux-gnu"
glslc --version
printf '#version 450\nlayout(local_size_x=1) in;\nvoid main() {}\n' | glslc --target-env=vulkan1.3 -fshader-stage=compute -o "$d/probe.spv" -
wc -c "$d/probe.spv"
cargo +1.90.0 --version
glslc --target-env=vulkan1.3 -O -o "$d/q6kp_screen.spv" crates/vk/shaders/q6kp_screen.comp
wc -c "$d/q6kp_screen.spv"
case "$1" in
    model) cargo +1.90.0 check --locked -p model --features vulkan --test qwen4_q4km ;;
    default) cargo +1.90.0 test --locked --no-run --workspace ;;
    api) cargo +1.90.0 test --locked -p serve --test pure -- --test-threads=1 --nocapture ;;
    *) exit 1 ;;
esac
date -u
