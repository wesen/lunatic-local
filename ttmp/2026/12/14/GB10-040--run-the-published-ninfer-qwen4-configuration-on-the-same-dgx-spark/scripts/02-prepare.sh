#!/bin/bash
set -euo pipefail
d=$(realpath "$(dirname "$0")")
date -u
sha256sum "$d/02-deps.py"
python3 -u "$d/02-deps.py" probe
python3 -u "$d/02-deps.py"
p=$d/.external/deps/usr
export PKG_CONFIG_PATH="$p/lib/aarch64-linux-gnu/pkgconfig"
for package in libjpeg libavformat libavcodec libavutil libswscale hwloc liburing libcurl; do
    printf "%s " "$package"
    pkg-config --modversion "$package"
    pkg-config --libs --cflags "$package"
done
src=$d/.external/ninfer
rev=c64a4600f9603ab41c2455845907d754b33c495b
if ! test -e "$src";then
    git clone --no-checkout --depth 1 https://github.com/Neroued/ninfer.git "$src"
fi
if ! git -C "$src" cat-file -e "$rev^{commit}" 2>/dev/null;then
    git -C "$src" fetch --depth 1 origin "$rev"
fi
git -C "$src" checkout --detach "$rev"
git -C "$src" status -sb
test "$(git -C "$src" rev-parse HEAD)" = "$rev"
git -C "$src" ls-tree HEAD third_party/
date -u
