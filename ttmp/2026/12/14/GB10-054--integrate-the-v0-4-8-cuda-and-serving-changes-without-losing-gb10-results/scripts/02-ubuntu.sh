#!/bin/bash
# Existing Ubuntu amd64 development host. Extract the two compiler packages locally.
set -euo pipefail
date -u
git rev-parse HEAD
d=$(realpath "$(dirname "$0")")/.external/sdk
mkdir -p "$d"
(
    cd "$d"
    for p in glslc libshaderc1;do
        file="${p}_2023.8-1build1_amd64.deb"
        if ! test -f "$file";then apt-get download "$p=2023.8-1build1";fi
    done
    echo 'ee5f737e570b4b1713b4db9c8f9ead8258726af457391af00264350e59810bd4  glslc_2023.8-1build1_amd64.deb'|sha256sum -c
    echo 'ebd699ab3feaf00676a7da0644dd74290f60cd1b34057256db90f60e126655b1  libshaderc1_2023.8-1build1_amd64.deb'|sha256sum -c
    for p in glslc libshaderc1;do dpkg-deb -x "${p}_2023.8-1build1_amd64.deb" .;done
)
export PATH="$d/usr/bin:/home/manuel/.cargo/bin:/usr/bin:/bin"
export LD_LIBRARY_PATH="$d/usr/lib/x86_64-linux-gnu"
glslc --version
printf '#version 450\nlayout(local_size_x=1) in;\nvoid main() {}\n' | glslc --target-env=vulkan1.3 -fshader-stage=compute -o "$d/probe.spv" -
wc -c "$d/probe.spv"
cargo +1.90.0 --version
cargo +1.90.0 check --locked -p model --features vulkan --test qwen4_q4km
